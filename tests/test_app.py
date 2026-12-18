from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parent.parent / "app.py")


def abrir():
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    return at


def texto(at):
    return " ".join(m.value for m in at.markdown)


def test_demo_abre_sin_clave(monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    at = abrir()
    assert "ficticios" in at.warning[0].value
    assert "Comprar a Energía Bajío" in texto(at)


def test_mover_temperatura_quita_alerta_de_voltaje():
    at = abrir()
    assert "1,009 V" in texto(at)
    next(n for n in at.number_input if n.label == "Temperatura mínima (°C)").set_value(15.0).run()
    assert "Descartado Fotovoltaica Centro" in texto(at) and "1,009 V;" not in texto(at)


def test_contrasena_incorrecta_no_procesa(monkeypatch):
    monkeypatch.setenv("APP_PASSWORD", "correcta")
    at = abrir()
    at.radio[0].set_value("Subir PDFs").run()
    next(t for t in at.text_input if t.label.startswith("Contraseña")).set_value("mala").run()
    assert at.error[0].value == "Contraseña incorrecta."
    assert at.button[0].disabled
