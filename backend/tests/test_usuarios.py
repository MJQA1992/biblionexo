"""Pruebas de la épica Gestión de Usuarios.

HU Registrar (Agregar) usuario y Consultar usuario (Sprint 1); Modificar
usuario y Eliminar usuario (Sprint 2).

Cada prueba usa una base SQLite en memoria, así no se toca biblionexo.db.
Ejecutar desde backend/:  .venv/bin/pytest -q
"""
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.conexion_bd import Base, get_db
from app.main import app
from app.entidades_bd import Ejemplar, Libro, Prestamo, Sancion, Usuario
from app.contratos_datos import UsuarioCreate, UsuarioUpdate
from app.seguridad_acceso import hash_password, verify_password
from reglas_negocio.reglas_usuarios import (
    consultar_usuarios,
    crear_usuario,
    eliminar_usuario,
    modificar_usuario,
)

PASSWORD = "Clave12345"


@pytest.fixture()
def db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine, autocommit=False, autoflush=False)()
    session.add_all([
        Usuario(cedula="11111111", nombres="Biblio", apellidos="Test", correo="biblio@test.local",
                telefono="04141111111", rol="Bibliotecario", password_hash=hash_password(PASSWORD)),
        Usuario(cedula="22222222", nombres="Lector", apellidos="Test", correo="lector@test.local",
                telefono="04142222222", rol="Lector", password_hash=hash_password(PASSWORD)),
    ])
    session.commit()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def client(db):
    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db
    yield TestClient(app)
    app.dependency_overrides.clear()


def auth_headers(client, correo):
    res = client.post("/api/v1/login", json={"correo": correo, "password": PASSWORD})
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def usuario_por_correo(db, correo):
    return db.query(Usuario).filter(Usuario.correo == correo).one()


def datos(**cambios):
    base = {
        "cedula": "30123456",
        "nombres": "Ana María",
        "apellidos": "Pérez Núñez",
        "correo": "ana@test.local",
        "telefono": "04121234567",
        "rol": "Lector",
        "password": PASSWORD,
    }
    base.update(cambios)
    return base


def crear_prestamo(db, usuario, devuelto=False):
    """Registra un libro, un ejemplar y un préstamo del usuario indicado."""
    libro = Libro(isbn=f"TEST-{usuario.id}-{devuelto}", titulo="Libro de prueba",
                  autor="Autor", categoria="Pruebas")
    libro.ejemplares.append(Ejemplar(codigo_inventario=f"{libro.isbn}-EJ01"))
    db.add(libro)
    db.flush()
    prestamo = Prestamo(
        usuario_id=usuario.id,
        ejemplar_id=libro.ejemplares[0].id,
        fecha_limite=date.today() + timedelta(days=7),
        fecha_devolucion=date.today() if devuelto else None,
    )
    db.add(prestamo)
    db.commit()
    return prestamo


# ---------- HU Registrar usuario: reglas de negocio ----------

def test_registrar_usuario_valido_normaliza_y_encripta(db):
    u = crear_usuario(db, UsuarioCreate(**datos(nombres="  Ana   María ", correo=" ANA@Test.Local ")))
    assert u.id is not None
    assert u.nombres == "Ana María"
    assert u.nombre == "Ana María Pérez Núñez"
    assert u.correo == "ana@test.local"
    assert u.password_hash != PASSWORD
    assert verify_password(PASSWORD, u.password_hash)


@pytest.mark.parametrize("cambios", [
    {"cedula": "11111111"},                 # cédula repetida
    {"correo": "BIBLIO@test.local"},        # correo repetido (sin importar mayúsculas)
])
def test_cedula_o_correo_duplicado_ca2(db, cambios):
    with pytest.raises(ValueError, match="El usuario ya está registrado"):
        crear_usuario(db, UsuarioCreate(**datos(**cambios)))


@pytest.mark.parametrize("campo", ["cedula", "nombres", "apellidos", "correo", "telefono", "password"])
def test_todos_los_campos_obligatorios(db, campo):
    with pytest.raises(ValueError, match="obligatorios"):
        crear_usuario(db, UsuarioCreate(**datos(**{campo: "   " if campo != "password" else ""})))


@pytest.mark.parametrize("cambios, mensaje", [
    ({"cedula": "V-30123456"}, "cédula debe contener únicamente números"),
    ({"cedula": "12345678901"}, "10 dígitos"),
    ({"telefono": "0412-1234567"}, "teléfono debe contener únicamente números"),
    ({"nombres": "Ana2"}, "nombres deben contener únicamente letras"),
    ({"apellidos": "Pérez!"}, "apellidos deben contener únicamente letras"),
    ({"correo": "sin-arroba"}, "formato válido"),
    ({"correo": "ana@dominio"}, "formato válido"),
    ({"password": "1234567"}, "al menos 8"),
    ({"rol": "Administrador"}, "rol"),
])
def test_formato_invalido_ca3(db, cambios, mensaje):
    with pytest.raises(ValueError, match=mensaje):
        crear_usuario(db, UsuarioCreate(**datos(**cambios)))


def test_consultar_usuarios_por_texto_cedula_y_rol(db):
    assert [u.correo for u in consultar_usuarios(db, q="lector")] == ["lector@test.local"]
    assert [u.correo for u in consultar_usuarios(db, q="2222")] == ["lector@test.local"]
    assert [u.rol for u in consultar_usuarios(db, rol="Bibliotecario")] == ["Bibliotecario"]
    assert len(consultar_usuarios(db)) == 2


# ---------- HU Registrar / Consultar usuario: API REST ----------

def test_bibliotecario_registra_usuario_201(client):
    res = client.post("/api/v1/usuarios", headers=auth_headers(client, "biblio@test.local"), json=datos())
    assert res.status_code == 201
    body = res.json()
    assert body["cedula"] == "30123456"
    assert body["nombre"] == "Ana María Pérez Núñez"
    assert "password" not in body and "password_hash" not in body


def test_lector_no_puede_registrar_usuarios_403(client):
    res = client.post("/api/v1/usuarios", headers=auth_headers(client, "lector@test.local"), json=datos())
    assert res.status_code == 403


def test_sin_sesion_responde_401(client):
    assert client.get("/api/v1/usuarios").status_code == 401


def test_regla_violada_responde_400_con_mensaje(client):
    res = client.post("/api/v1/usuarios", headers=auth_headers(client, "biblio@test.local"),
                      json=datos(cedula="11111111"))
    assert res.status_code == 400
    assert res.json()["detail"] == "El usuario ya está registrado."


def test_consultar_usuarios_filtrando_por_rol(client):
    res = client.get("/api/v1/usuarios?rol=Lector", headers=auth_headers(client, "biblio@test.local"))
    assert res.status_code == 200
    assert {u["rol"] for u in res.json()} == {"Lector"}


# ---------- HU Modificar usuario (Sprint 2) ----------

def test_modificar_usuario_normaliza_y_conserva_campos_omitidos(db):
    biblio = usuario_por_correo(db, "biblio@test.local")
    lector = usuario_por_correo(db, "lector@test.local")
    u = modificar_usuario(
        db,
        UsuarioUpdate(usuario_id=lector.id, nombres="  Lector  Editado ", telefono="02125550000"),
        solicitante_id=biblio.id,
    )
    assert u.nombres == "Lector Editado"
    assert u.telefono == "02125550000"
    assert u.cedula == "22222222"
    assert u.rol == "Lector"
    assert verify_password(PASSWORD, u.password_hash)


def test_modificar_usuario_cambia_contrasena_cifrada(db):
    biblio = usuario_por_correo(db, "biblio@test.local")
    lector = usuario_por_correo(db, "lector@test.local")
    u = modificar_usuario(db, UsuarioUpdate(usuario_id=lector.id, password="NuevaClave2026"),
                          solicitante_id=biblio.id)
    assert u.password_hash != "NuevaClave2026"
    assert verify_password("NuevaClave2026", u.password_hash)


def test_modificar_usuario_puede_reenviar_su_propia_cedula_y_correo(db):
    biblio = usuario_por_correo(db, "biblio@test.local")
    lector = usuario_por_correo(db, "lector@test.local")
    u = modificar_usuario(
        db,
        UsuarioUpdate(usuario_id=lector.id, cedula="22222222", correo="LECTOR@test.local"),
        solicitante_id=biblio.id,
    )
    assert u.correo == "lector@test.local"


def test_modificar_usuario_inexistente(db):
    with pytest.raises(LookupError, match="No existe"):
        modificar_usuario(db, UsuarioUpdate(usuario_id=999, nombres="Ana"), solicitante_id=1)


def test_modificar_usuario_sin_campos(db):
    lector = usuario_por_correo(db, "lector@test.local")
    with pytest.raises(ValueError, match="al menos un campo"):
        modificar_usuario(db, UsuarioUpdate(usuario_id=lector.id), solicitante_id=1)


@pytest.mark.parametrize("cambios, mensaje", [
    ({"nombres": "   "}, "no pueden estar vacíos"),
    ({"cedula": "12A"}, "cédula debe contener únicamente números"),
    ({"telefono": "+58412"}, "teléfono debe contener únicamente números"),
    ({"apellidos": "Test3"}, "apellidos deben contener únicamente letras"),
    ({"correo": "sin-arroba"}, "formato válido"),
    ({"cedula": "11111111"}, "ya están registrados por otro usuario"),
    ({"correo": "biblio@test.local"}, "ya están registrados por otro usuario"),
    ({"password": "1234567"}, "al menos 8"),
    ({"rol": "Administrador"}, "rol"),
])
def test_modificar_usuario_reglas_violadas(db, cambios, mensaje):
    lector = usuario_por_correo(db, "lector@test.local")
    with pytest.raises(ValueError, match=mensaje):
        modificar_usuario(db, UsuarioUpdate(usuario_id=lector.id, **cambios), solicitante_id=1)


def test_bibliotecario_no_puede_cambiar_su_propio_rol(db):
    biblio = usuario_por_correo(db, "biblio@test.local")
    with pytest.raises(ValueError, match="propio rol"):
        modificar_usuario(db, UsuarioUpdate(usuario_id=biblio.id, rol="Lector"),
                          solicitante_id=biblio.id)


def test_no_se_quita_el_rol_al_ultimo_bibliotecario(db):
    biblio = usuario_por_correo(db, "biblio@test.local")
    lector = usuario_por_correo(db, "lector@test.local")
    with pytest.raises(ValueError, match="al menos un usuario Bibliotecario"):
        modificar_usuario(db, UsuarioUpdate(usuario_id=biblio.id, rol="Lector"),
                          solicitante_id=lector.id)


def test_api_modificar_usuario_200(client, db):
    lector = usuario_por_correo(db, "lector@test.local")
    res = client.put(f"/api/v1/usuarios/{lector.id}", headers=auth_headers(client, "biblio@test.local"),
                     json={"apellidos": "Editado"})
    assert res.status_code == 200
    body = res.json()
    assert body["nombre"] == "Lector Editado"
    assert "password" not in body and "password_hash" not in body


def test_api_modificar_usuario_404_y_400(client, db):
    lector = usuario_por_correo(db, "lector@test.local")
    headers = auth_headers(client, "biblio@test.local")
    assert client.put("/api/v1/usuarios/999", headers=headers, json={"nombres": "Ana"}).status_code == 404
    res = client.put(f"/api/v1/usuarios/{lector.id}", headers=headers, json={"cedula": "11111111"})
    assert res.status_code == 400
    assert "ya están registrados" in res.json()["detail"]


# ---------- HU Eliminar usuario (Sprint 2) ----------

def test_eliminar_usuario_sin_movimientos(db):
    biblio = usuario_por_correo(db, "biblio@test.local")
    lector = usuario_por_correo(db, "lector@test.local")
    resumen = eliminar_usuario(db, lector.id, solicitante_id=biblio.id)
    assert resumen["cedula"] == "22222222"
    assert db.query(Usuario).filter(Usuario.id == lector.id).first() is None


def test_eliminar_usuario_inexistente(db):
    with pytest.raises(LookupError, match="No existe"):
        eliminar_usuario(db, 999, solicitante_id=1)


def test_no_puede_eliminar_su_propia_cuenta(db):
    biblio = usuario_por_correo(db, "biblio@test.local")
    with pytest.raises(ValueError, match="propia cuenta"):
        eliminar_usuario(db, biblio.id, solicitante_id=biblio.id)


def test_no_elimina_usuario_con_prestamo_activo(db):
    biblio = usuario_por_correo(db, "biblio@test.local")
    lector = usuario_por_correo(db, "lector@test.local")
    crear_prestamo(db, lector)
    with pytest.raises(ValueError, match=r"préstamo\(s\) activo"):
        eliminar_usuario(db, lector.id, solicitante_id=biblio.id)


def test_no_elimina_usuario_con_historial_de_prestamos(db):
    biblio = usuario_por_correo(db, "biblio@test.local")
    lector = usuario_por_correo(db, "lector@test.local")
    crear_prestamo(db, lector, devuelto=True)
    with pytest.raises(ValueError, match="historial de préstamos"):
        eliminar_usuario(db, lector.id, solicitante_id=biblio.id)


def test_no_elimina_usuario_con_sanciones(db):
    biblio = usuario_por_correo(db, "biblio@test.local")
    lector = usuario_por_correo(db, "lector@test.local")
    db.add(Sancion(usuario_id=lector.id, motivo="Prueba", fecha_fin=date.today()))
    db.commit()
    with pytest.raises(ValueError, match="sanciones"):
        eliminar_usuario(db, lector.id, solicitante_id=biblio.id)


def test_api_eliminar_usuario_200_y_404(client, db):
    lector = usuario_por_correo(db, "lector@test.local")
    headers = auth_headers(client, "biblio@test.local")
    res = client.delete(f"/api/v1/usuarios/{lector.id}", headers=headers)
    assert res.status_code == 200
    assert "fue eliminado exitosamente" in res.json()["mensaje"]
    assert client.delete(f"/api/v1/usuarios/{lector.id}", headers=headers).status_code == 404


def test_api_eliminar_propia_cuenta_409(client, db):
    biblio = usuario_por_correo(db, "biblio@test.local")
    res = client.delete(f"/api/v1/usuarios/{biblio.id}", headers=auth_headers(client, "biblio@test.local"))
    assert res.status_code == 409


def test_lector_no_puede_modificar_ni_eliminar_403(client, db):
    biblio = usuario_por_correo(db, "biblio@test.local")
    headers = auth_headers(client, "lector@test.local")
    assert client.put(f"/api/v1/usuarios/{biblio.id}", headers=headers,
                      json={"nombres": "Ana"}).status_code == 403
    assert client.delete(f"/api/v1/usuarios/{biblio.id}", headers=headers).status_code == 403
