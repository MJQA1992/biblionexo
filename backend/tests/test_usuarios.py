"""Pruebas de la épica Gestión de Usuarios.

HU Agregar usuario y Consultar usuario (Sprint 1); Modificar usuario y
Eliminar usuario (Sprint 2).

Cada prueba usa una base SQLite en memoria, así no se toca biblionexo.db.
Ejecutar desde backend/:  pytest -q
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
        Usuario(nombre="Biblio Test", correo="biblio@test.local", rol="Bibliotecario",
                password_hash=hash_password(PASSWORD)),
        Usuario(nombre="Lector Test", correo="lector@test.local", rol="Lector",
                password_hash=hash_password(PASSWORD)),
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


def datos(**cambios):
    base = {"nombre": "Ana Pérez", "correo": "ana@test.local", "rol": "Lector", "password": PASSWORD}
    base.update(cambios)
    return UsuarioCreate(**base)


# ---------- Reglas de negocio (reglas_negocio/reglas_usuarios.py) ----------

def test_registrar_usuario_valido_normaliza_y_encripta(db):
    u = crear_usuario(db, datos(nombre="  Ana Pérez ", correo="  ANA@Test.Local "))
    assert u.id is not None
    assert u.nombre == "Ana Pérez"
    assert u.correo == "ana@test.local"
    assert u.password_hash != PASSWORD
    assert verify_password(PASSWORD, u.password_hash)


def test_correo_duplicado_se_rechaza_sin_importar_mayusculas(db):
    with pytest.raises(ValueError, match="Ya existe"):
        crear_usuario(db, datos(correo="BIBLIO@test.local"))


@pytest.mark.parametrize("campo", ["nombre", "correo", "password"])
def test_campos_obligatorios(db, campo):
    with pytest.raises(ValueError, match="obligatorios"):
        crear_usuario(db, datos(**{campo: "   " if campo != "password" else ""}))


@pytest.mark.parametrize("correo", ["sin-arroba", "ana@dominio", "ana perez@test.com", "@test.com"])
def test_correo_con_formato_invalido(db, correo):
    with pytest.raises(ValueError, match="formato válido"):
        crear_usuario(db, datos(correo=correo))


def test_contrasena_menor_a_8_caracteres(db):
    with pytest.raises(ValueError, match="al menos 8"):
        crear_usuario(db, datos(password="1234567"))


@pytest.mark.parametrize("rol", ["Administrador", "lector", ""])
def test_rol_invalido(db, rol):
    with pytest.raises(ValueError, match="rol"):
        crear_usuario(db, datos(rol=rol))


def test_consultar_usuarios_por_texto_y_por_rol(db):
    assert [u.correo for u in consultar_usuarios(db, q="lector")] == ["lector@test.local"]
    assert [u.rol for u in consultar_usuarios(db, rol="Bibliotecario")] == ["Bibliotecario"]
    assert len(consultar_usuarios(db)) == 2


# ---------- API REST (enrutadores/usuarios.py) ----------

def test_bibliotecario_registra_usuario_201(client):
    res = client.post("/api/v1/usuarios", headers=auth_headers(client, "biblio@test.local"),
                      json={"nombre": "Ana Pérez", "correo": "ana@test.local", "rol": "Lector",
                            "password": PASSWORD})
    assert res.status_code == 201
    body = res.json()
    assert body["correo"] == "ana@test.local"
    assert "password" not in body and "password_hash" not in body


def test_lector_no_puede_registrar_usuarios_403(client):
    res = client.post("/api/v1/usuarios", headers=auth_headers(client, "lector@test.local"),
                      json={"nombre": "X", "correo": "x@test.local", "password": PASSWORD})
    assert res.status_code == 403


def test_sin_sesion_responde_401(client):
    assert client.get("/api/v1/usuarios").status_code == 401


def test_regla_violada_responde_400_con_mensaje(client):
    res = client.post("/api/v1/usuarios", headers=auth_headers(client, "biblio@test.local"),
                      json={"nombre": "Ana", "correo": "ana-sin-arroba", "password": PASSWORD})
    assert res.status_code == 400
    assert "formato válido" in res.json()["detail"]


def test_consultar_usuarios_filtrando_por_rol(client):
    res = client.get("/api/v1/usuarios?rol=Lector", headers=auth_headers(client, "biblio@test.local"))
    assert res.status_code == 200
    assert {u["rol"] for u in res.json()} == {"Lector"}


# ---------- Sprint 2: HU Modificar usuario / Eliminar usuario ----------

def usuario_por_correo(db, correo):
    return db.query(Usuario).filter(Usuario.correo == correo).one()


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


def test_modificar_usuario_normaliza_y_conserva_campos_omitidos(db):
    biblio = usuario_por_correo(db, "biblio@test.local")
    lector = usuario_por_correo(db, "lector@test.local")
    u = modificar_usuario(
        db,
        UsuarioUpdate(usuario_id=lector.id, nombre="  Lector Editado ", correo=" NUEVO@Test.Local "),
        solicitante_id=biblio.id,
    )
    assert u.nombre == "Lector Editado"
    assert u.correo == "nuevo@test.local"
    assert u.rol == "Lector"
    assert verify_password(PASSWORD, u.password_hash)


def test_modificar_usuario_cambia_contrasena_cifrada(db):
    biblio = usuario_por_correo(db, "biblio@test.local")
    lector = usuario_por_correo(db, "lector@test.local")
    u = modificar_usuario(db, UsuarioUpdate(usuario_id=lector.id, password="NuevaClave2026"),
                          solicitante_id=biblio.id)
    assert u.password_hash != "NuevaClave2026"
    assert verify_password("NuevaClave2026", u.password_hash)


def test_modificar_usuario_puede_conservar_su_propio_correo(db):
    biblio = usuario_por_correo(db, "biblio@test.local")
    lector = usuario_por_correo(db, "lector@test.local")
    u = modificar_usuario(db, UsuarioUpdate(usuario_id=lector.id, correo="LECTOR@test.local"),
                          solicitante_id=biblio.id)
    assert u.correo == "lector@test.local"


def test_modificar_usuario_inexistente(db):
    with pytest.raises(LookupError, match="No existe"):
        modificar_usuario(db, UsuarioUpdate(usuario_id=999, nombre="X"), solicitante_id=1)


def test_modificar_usuario_sin_campos(db):
    lector = usuario_por_correo(db, "lector@test.local")
    with pytest.raises(ValueError, match="al menos un campo"):
        modificar_usuario(db, UsuarioUpdate(usuario_id=lector.id), solicitante_id=1)


@pytest.mark.parametrize("cambios, mensaje", [
    ({"nombre": "   "}, "nombre no puede estar vacío"),
    ({"nombre": "A" * 121}, "120 caracteres"),
    ({"correo": ""}, "correo no puede estar vacío"),
    ({"correo": "sin-arroba"}, "formato válido"),
    ({"correo": "biblio@test.local"}, "Ya existe otro usuario"),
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


def test_eliminar_usuario_sin_movimientos(db):
    biblio = usuario_por_correo(db, "biblio@test.local")
    lector = usuario_por_correo(db, "lector@test.local")
    resumen = eliminar_usuario(db, lector.id, solicitante_id=biblio.id)
    assert resumen["correo"] == "lector@test.local"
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
    with pytest.raises(ValueError, match="préstamo\\(s\\) activo"):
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


def test_api_modificar_usuario_200(client, db):
    lector = usuario_por_correo(db, "lector@test.local")
    res = client.put(f"/api/v1/usuarios/{lector.id}", headers=auth_headers(client, "biblio@test.local"),
                     json={"nombre": "Lector Editado"})
    assert res.status_code == 200
    body = res.json()
    assert body["nombre"] == "Lector Editado"
    assert "password" not in body and "password_hash" not in body


def test_api_modificar_usuario_404_y_400(client):
    headers = auth_headers(client, "biblio@test.local")
    assert client.put("/api/v1/usuarios/999", headers=headers, json={"nombre": "X"}).status_code == 404
    res = client.put("/api/v1/usuarios/2", headers=headers, json={"correo": "biblio@test.local"})
    assert res.status_code == 400
    assert "Ya existe otro usuario" in res.json()["detail"]


def test_api_eliminar_usuario_200_y_404(client, db):
    lector = usuario_por_correo(db, "lector@test.local")
    headers = auth_headers(client, "biblio@test.local")
    res = client.delete(f"/api/v1/usuarios/{lector.id}", headers=headers)
    assert res.status_code == 200
    assert res.json()["usuario"]["id"] == lector.id
    assert client.delete(f"/api/v1/usuarios/{lector.id}", headers=headers).status_code == 404


def test_api_eliminar_propia_cuenta_409(client, db):
    biblio = usuario_por_correo(db, "biblio@test.local")
    res = client.delete(f"/api/v1/usuarios/{biblio.id}", headers=auth_headers(client, "biblio@test.local"))
    assert res.status_code == 409


def test_lector_no_puede_modificar_ni_eliminar_403(client, db):
    biblio = usuario_por_correo(db, "biblio@test.local")
    headers = auth_headers(client, "lector@test.local")
    assert client.put(f"/api/v1/usuarios/{biblio.id}", headers=headers,
                      json={"nombre": "X"}).status_code == 403
    assert client.delete(f"/api/v1/usuarios/{biblio.id}", headers=headers).status_code == 403
