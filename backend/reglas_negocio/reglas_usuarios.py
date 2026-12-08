"""Servicio de dominio de la épica Gestión de Usuarios.

Implementa las reglas de las HU Agregar usuario y Consultar usuario (Sprint 1)
y Modificar usuario y Eliminar usuario (Sprint 2). Las validaciones se
ejecutan en orden y la primera que falla lanza ValueError; si el usuario
indicado no existe se lanza LookupError.

Reglas de negocio de la HU Registrar Usuario (compartidas con Modificar):
    - Cédula y correo únicos.
    - Todos los campos obligatorios.
    - Cédula y teléfono: únicamente números.
    - Nombres y apellidos: únicamente letras.
    - Correo con formato usuario@dominio.
"""
import re
from typing import Optional
from sqlalchemy.orm import Session
from sqlalchemy import or_
from app.contratos_datos import UsuarioCreate, UsuarioUpdate
from app.entidades_bd import Prestamo, Sancion, Usuario
from app.seguridad_acceso import hash_password

# Roles admitidos (comparación exacta, sensible a mayúsculas).
ROLES_VALIDOS = {"Bibliotecario", "Lector"}
ROL_BIBLIOTECARIO = "Bibliotecario"

# Formatos (coinciden con las longitudes de columna de entidades_bd.py).
PATRON_CORREO = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PATRON_SOLO_LETRAS = re.compile(r"^[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+( [A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+)*$")
PATRON_SOLO_NUMEROS = re.compile(r"^\d+$")
LONGITUD_MAX_CEDULA = 10
LONGITUD_MAX_NOMBRE = 60  # nombres y apellidos, cada uno
LONGITUD_MAX_CORREO = 120
LONGITUD_MAX_TELEFONO = 15
LONGITUD_MIN_PASSWORD = 8

MENSAJE_USUARIO_DUPLICADO = "El usuario ya está registrado."


# ---------- Normalización y validación de cada campo ----------

def _normalizar_espacios(valor: Optional[str]) -> str:
    """Quita espacios externos y deja un solo espacio entre palabras."""
    return " ".join((valor or "").split())


def _validar_cedula(cedula: str) -> None:
    if not PATRON_SOLO_NUMEROS.match(cedula):
        raise ValueError("La cédula debe contener únicamente números.")
    if len(cedula) > LONGITUD_MAX_CEDULA:
        raise ValueError(f"La cédula no puede superar {LONGITUD_MAX_CEDULA} dígitos.")


def _validar_solo_letras(valor: str, campo: str) -> None:
    if not PATRON_SOLO_LETRAS.match(valor):
        raise ValueError(f"Los {campo} deben contener únicamente letras.")
    if len(valor) > LONGITUD_MAX_NOMBRE:
        raise ValueError(f"Los {campo} no pueden superar {LONGITUD_MAX_NOMBRE} caracteres.")


def _validar_correo(correo: str) -> None:
    if len(correo) > LONGITUD_MAX_CORREO:
        raise ValueError(f"El correo no puede superar {LONGITUD_MAX_CORREO} caracteres.")
    if not PATRON_CORREO.match(correo):
        raise ValueError("El correo no tiene un formato válido (ej. usuario@dominio.com).")


def _validar_telefono(telefono: str) -> None:
    if not PATRON_SOLO_NUMEROS.match(telefono):
        raise ValueError("El teléfono debe contener únicamente números.")
    if len(telefono) > LONGITUD_MAX_TELEFONO:
        raise ValueError(f"El teléfono no puede superar {LONGITUD_MAX_TELEFONO} dígitos.")


def _validar_password(password: str) -> None:
    if len(password) < LONGITUD_MIN_PASSWORD:
        raise ValueError(f"La contraseña debe tener al menos {LONGITUD_MIN_PASSWORD} caracteres.")


def _validar_rol(rol: str) -> None:
    if rol not in ROLES_VALIDOS:
        raise ValueError("El rol debe ser 'Bibliotecario' o 'Lector'.")


def _usuario_duplicado(
    db: Session,
    cedula: Optional[str] = None,
    correo: Optional[str] = None,
    excluir_id: Optional[int] = None,
) -> bool:
    """Indica si otro usuario ya tiene la cédula o el correo indicados.

    Args:
        db: sesión de base de datos.
        cedula: cédula normalizada (None = no se compara).
        correo: correo normalizado (None = no se compara).
        excluir_id: id del usuario que se está modificando, para no
            compararlo consigo mismo.

    Returns:
        bool: True si la cédula o el correo pertenecen a otro usuario.
    """
    condiciones = []
    if cedula is not None:
        condiciones.append(Usuario.cedula == cedula)
    if correo is not None:
        condiciones.append(Usuario.correo == correo)
    if not condiciones:
        return False
    query = db.query(Usuario).filter(or_(*condiciones))
    if excluir_id is not None:
        query = query.filter(Usuario.id != excluir_id)
    return query.first() is not None


# ---------- HU Agregar usuario (Registrar Usuario) ----------

def crear_usuario(db: Session, datos: UsuarioCreate) -> Usuario:
    """Registra un usuario nuevo con la contraseña cifrada.

    Normaliza los textos (sin espacios sobrantes; correo en minúsculas) y
    valida, en este orden:
        1. Todos los campos son obligatorios.
        2. Cédula: únicamente números (hasta 10).
        3. Nombres y apellidos: únicamente letras (hasta 60 cada uno).
        4. Correo con formato válido (hasta 120).
        5. Teléfono: únicamente números (hasta 15).
        6. Contraseña de al menos 8 caracteres.
        7. Rol "Bibliotecario" o "Lector".
        8. Cédula y correo no registrados previamente.

    Args:
        db: sesión de base de datos.
        datos: cédula, nombres, apellidos, correo, teléfono, rol y contraseña.

    Returns:
        Usuario: usuario persistido (la contraseña se guarda como hash).

    Raises:
        ValueError: con un mensaje descriptivo si alguna regla falla.
    """
    cedula = (datos.cedula or "").strip()
    nombres = _normalizar_espacios(datos.nombres)
    apellidos = _normalizar_espacios(datos.apellidos)
    correo = (datos.correo or "").strip().lower()
    telefono = (datos.telefono or "").strip()
    rol = (datos.rol or "").strip()
    password = datos.password or ""

    if not all([cedula, nombres, apellidos, correo, telefono, password]):
        raise ValueError("Todos los campos son obligatorios.")
    _validar_cedula(cedula)
    _validar_solo_letras(nombres, "nombres")
    _validar_solo_letras(apellidos, "apellidos")
    _validar_correo(correo)
    _validar_telefono(telefono)
    _validar_password(password)
    _validar_rol(rol)
    if _usuario_duplicado(db, cedula=cedula, correo=correo):
        raise ValueError(MENSAJE_USUARIO_DUPLICADO)

    nuevo = Usuario(
        cedula=cedula,
        nombres=nombres,
        apellidos=apellidos,
        correo=correo,
        telefono=telefono,
        rol=rol,
        password_hash=hash_password(password),
    )
    db.add(nuevo)
    db.commit()
    db.refresh(nuevo)
    return nuevo


# ---------- HU Consultar usuario ----------

def consultar_usuarios(db: Session, q: str = "", rol: str = "") -> list[Usuario]:
    """Busca usuarios por texto y/o rol.

    Args:
        db: sesión de base de datos.
        q: texto parcial, sin distinguir mayúsculas, en cédula, nombres,
            apellidos o correo.
        rol: rol exacto; vacío = todos los roles.

    Returns:
        list[Usuario]: usuarios coincidentes ordenados por id ascendente.
    """
    query = db.query(Usuario)
    if q and q.strip():
        patron = f"%{q.strip()}%"
        query = query.filter(
            or_(
                Usuario.cedula.ilike(patron),
                Usuario.nombres.ilike(patron),
                Usuario.apellidos.ilike(patron),
                Usuario.correo.ilike(patron),
            )
        )
    if rol and rol.strip():
        query = query.filter(Usuario.rol == rol.strip())
    return query.order_by(Usuario.id.asc()).all()


# ---------- HU Modificar usuario (Sprint 2) ----------

def modificar_usuario(db: Session, datos: UsuarioUpdate, solicitante_id: int) -> Usuario:
    """Modifica los datos y el acceso (rol, contraseña) de un usuario existente.

    Solo se cambian los campos enviados (distintos de None). Aplica las
    mismas normalizaciones y reglas de formato que ``crear_usuario`` y
    valida, en este orden:
        1. El usuario existe.
        2. Se envió al menos un campo a modificar.
        3. Ningún campo enviado está vacío.
        4. Formato de cédula, nombres, apellidos, correo, teléfono,
           contraseña y rol (mismas reglas que Registrar Usuario).
        5. La cédula y el correo no pertenecen a otro usuario.
        6. El bibliotecario autenticado no puede cambiar su propio rol.
        7. No se puede quitar el rol al último Bibliotecario del sistema.

    Args:
        db: sesión de base de datos.
        datos: id del usuario y campos a modificar.
        solicitante_id: id del bibliotecario autenticado que hace el cambio.

    Returns:
        Usuario: usuario actualizado (la contraseña nueva se guarda como hash).

    Raises:
        LookupError: si no existe un usuario con el id indicado.
        ValueError: con un mensaje descriptivo si alguna regla falla.
    """
    usuario = db.query(Usuario).filter(Usuario.id == datos.usuario_id).first()
    if usuario is None:
        raise LookupError(f"No existe un usuario registrado con ID {datos.usuario_id}.")

    enviados = (datos.cedula, datos.nombres, datos.apellidos, datos.correo,
                datos.telefono, datos.rol, datos.password)
    if all(v is None for v in enviados):
        raise ValueError("Debe indicar al menos un campo a modificar.")

    cedula = datos.cedula.strip() if datos.cedula is not None else None
    nombres = _normalizar_espacios(datos.nombres) if datos.nombres is not None else None
    apellidos = _normalizar_espacios(datos.apellidos) if datos.apellidos is not None else None
    correo = datos.correo.strip().lower() if datos.correo is not None else None
    telefono = datos.telefono.strip() if datos.telefono is not None else None
    rol = datos.rol.strip() if datos.rol is not None else None
    password = datos.password

    if any(v == "" for v in (cedula, nombres, apellidos, correo, telefono, rol, password)):
        raise ValueError("Los campos enviados no pueden estar vacíos.")

    if cedula is not None:
        _validar_cedula(cedula)
    if nombres is not None:
        _validar_solo_letras(nombres, "nombres")
    if apellidos is not None:
        _validar_solo_letras(apellidos, "apellidos")
    if correo is not None:
        _validar_correo(correo)
    if telefono is not None:
        _validar_telefono(telefono)
    if password is not None:
        _validar_password(password)
    if rol is not None:
        _validar_rol(rol)

    if _usuario_duplicado(db, cedula=cedula, correo=correo, excluir_id=usuario.id):
        raise ValueError("La cédula o el correo ya están registrados por otro usuario.")

    pierde_rol_bibliotecario = (
        rol is not None and usuario.rol == ROL_BIBLIOTECARIO and rol != ROL_BIBLIOTECARIO
    )
    if pierde_rol_bibliotecario and usuario.id == solicitante_id:
        raise ValueError("No puede cambiar su propio rol mientras tiene la sesión iniciada.")
    if pierde_rol_bibliotecario:
        total_bibliotecarios = db.query(Usuario).filter(Usuario.rol == ROL_BIBLIOTECARIO).count()
        if total_bibliotecarios <= 1:
            raise ValueError("El sistema debe conservar al menos un usuario Bibliotecario.")

    if cedula is not None:
        usuario.cedula = cedula
    if nombres is not None:
        usuario.nombres = nombres
    if apellidos is not None:
        usuario.apellidos = apellidos
    if correo is not None:
        usuario.correo = correo
    if telefono is not None:
        usuario.telefono = telefono
    if rol is not None:
        usuario.rol = rol
    if password is not None:
        usuario.password_hash = hash_password(password)

    db.commit()
    db.refresh(usuario)
    return usuario


# ---------- HU Eliminar usuario (Sprint 2) ----------

def eliminar_usuario(db: Session, usuario_id: int, solicitante_id: int) -> dict:
    """Elimina físicamente un usuario sin préstamos ni sanciones registrados.

    Reglas de negocio:
        1. El usuario debe existir.
        2. El bibliotecario autenticado no puede eliminar su propia cuenta.
        3. No se elimina un usuario con préstamos activos (primero se
           registra la devolución).
        4. No se elimina un usuario con historial de préstamos o sanciones,
           para preservar la integridad referencial y la trazabilidad de la
           circulación y del historial disciplinario.

    Args:
        db: sesión de base de datos.
        usuario_id: identificador del usuario a eliminar.
        solicitante_id: id del bibliotecario autenticado que hace la operación.

    Returns:
        dict: resumen con ``id``, ``cedula``, ``nombre``, ``correo`` y ``rol``
        del usuario eliminado.

    Raises:
        LookupError: si no existe un usuario con el id indicado.
        ValueError: si alguna de las reglas 2 a 4 impide la eliminación.
    """
    usuario = db.query(Usuario).filter(Usuario.id == usuario_id).first()
    if usuario is None:
        raise LookupError(f"No existe un usuario registrado con ID {usuario_id}.")

    if usuario.id == solicitante_id:
        raise ValueError("No puede eliminar su propia cuenta mientras tiene la sesión iniciada.")

    prestamos_activos = (
        db.query(Prestamo)
        .filter(Prestamo.usuario_id == usuario_id, Prestamo.fecha_devolucion.is_(None))
        .count()
    )
    if prestamos_activos:
        raise ValueError(
            f"No se puede eliminar el usuario porque tiene {prestamos_activos} "
            "préstamo(s) activo(s). Registre la devolución primero."
        )

    if db.query(Prestamo).filter(Prestamo.usuario_id == usuario_id).first() is not None:
        raise ValueError(
            "No se puede eliminar el usuario porque tiene historial de préstamos registrado."
        )

    if db.query(Sancion).filter(Sancion.usuario_id == usuario_id).first() is not None:
        raise ValueError("No se puede eliminar el usuario porque tiene sanciones registradas.")

    resumen = {
        "id": usuario.id,
        "cedula": usuario.cedula,
        "nombre": usuario.nombre,
        "correo": usuario.correo,
        "rol": usuario.rol,
    }

    db.delete(usuario)
    db.commit()
    return resumen
