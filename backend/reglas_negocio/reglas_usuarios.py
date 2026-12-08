"""Servicio de dominio de la épica Gestión de Usuarios.

Implementa las reglas de las HU Agregar usuario y Consultar usuario (Sprint 1)
y Modificar usuario y Eliminar usuario (Sprint 2). Las validaciones se
ejecutan en orden y la primera que falla lanza ValueError; si el usuario
indicado no existe se lanza LookupError.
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

# Reglas de la épica Gestión de Usuarios (HU Registrar Usuario)
# Formato mínimo de correo: <texto>@<texto>.<texto>, sin espacios ni '@' extra.
PATRON_CORREO = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
LONGITUD_MAX_TEXTO = 120  # coincide con String(120) de nombre y correo en models.py
LONGITUD_MIN_PASSWORD = 8
ROL_BIBLIOTECARIO = "Bibliotecario"

def _correo_en_uso(db: Session, correo: str, excluir_id: Optional[int] = None) -> bool:
    """Indica si el correo ya pertenece a otro usuario.

    Args:
        db: sesión de base de datos.
        correo: correo ya normalizado (sin espacios y en minúsculas).
        excluir_id: id del usuario que se está modificando, para no
            compararlo consigo mismo.

    Returns:
        bool: True si otro usuario ya tiene ese correo.
    """
    query = db.query(Usuario).filter(Usuario.correo == correo)
    if excluir_id is not None:
        query = query.filter(Usuario.id != excluir_id)
    return query.first() is not None

def crear_usuario(db: Session, datos: UsuarioCreate) -> Usuario:
    """Registra un usuario nuevo con la contraseña cifrada.

    Normaliza el nombre (sin espacios externos) y el correo (sin espacios y
    en minúsculas) y valida, en este orden:
        1. Nombre, correo y contraseña no vacíos.
        2. Nombre y correo de hasta 120 caracteres.
        3. Correo con formato válido.
        4. Contraseña de al menos 8 caracteres.
        5. Rol "Bibliotecario" o "Lector".
        6. Correo no registrado previamente.

    Args:
        db: sesión de base de datos.
        datos: nombre, correo, rol y contraseña en texto plano.

    Returns:
        Usuario: usuario persistido (la contraseña se guarda como hash).

    Raises:
        ValueError: con un mensaje descriptivo si alguna regla falla.
    """
    nombre = (datos.nombre or "").strip()
    correo = (datos.correo or "").strip().lower()
    rol = (datos.rol or "").strip()
    password = datos.password or ""

    if not nombre or not correo or not password:
        raise ValueError("Nombre, correo y contraseña son obligatorios.")
    if len(nombre) > LONGITUD_MAX_TEXTO or len(correo) > LONGITUD_MAX_TEXTO:
        raise ValueError(f"El nombre y el correo no pueden superar {LONGITUD_MAX_TEXTO} caracteres.")
    if not PATRON_CORREO.match(correo):
        raise ValueError("El correo no tiene un formato válido (ej. nombre@dominio.com).")
    if len(password) < LONGITUD_MIN_PASSWORD:
        raise ValueError(f"La contraseña debe tener al menos {LONGITUD_MIN_PASSWORD} caracteres.")
    if rol not in ROLES_VALIDOS:
        raise ValueError("El rol debe ser 'Bibliotecario' o 'Lector'.")
    if _correo_en_uso(db, correo):
        raise ValueError(f"Ya existe un usuario registrado con el correo '{correo}'.")

    nuevo = Usuario(
        nombre=nombre,
        correo=correo,
        rol=rol,
        password_hash=hash_password(password),
    )
    db.add(nuevo)
    db.commit()
    db.refresh(nuevo)
    return nuevo

def consultar_usuarios(db: Session, q: str = "", rol: str = "") -> list[Usuario]:
    """Busca usuarios por texto y/o rol.

    Args:
        db: sesión de base de datos.
        q: texto parcial, sin distinguir mayúsculas, en nombre o correo.
        rol: rol exacto; vacío = todos los roles.

    Returns:
        list[Usuario]: usuarios coincidentes ordenados por id ascendente.
    """
    query = db.query(Usuario)
    if q and q.strip():
        patron = f"%{q.strip()}%"
        query = query.filter(or_(Usuario.nombre.ilike(patron), Usuario.correo.ilike(patron)))
    if rol and rol.strip():
        query = query.filter(Usuario.rol == rol.strip())
    return query.order_by(Usuario.id.asc()).all()

def modificar_usuario(db: Session, datos: UsuarioUpdate, solicitante_id: int) -> Usuario:
    """Modifica los datos de un usuario existente.

    Solo se cambian los campos enviados (distintos de None). Aplica las mismas
    normalizaciones que ``crear_usuario`` y valida, en este orden:
        1. El usuario existe.
        2. Se envió al menos un campo a modificar.
        3. Nombre no vacío y de hasta 120 caracteres.
        4. Correo no vacío, de hasta 120 caracteres, con formato válido y no
           registrado por otro usuario.
        5. Contraseña nueva de al menos 8 caracteres.
        6. Rol "Bibliotecario" o "Lector".
        7. El bibliotecario autenticado no puede cambiar su propio rol.
        8. No se puede quitar el rol al último Bibliotecario del sistema.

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

    if all(v is None for v in (datos.nombre, datos.correo, datos.rol, datos.password)):
        raise ValueError("Debe indicar al menos un campo a modificar.")

    nombre = datos.nombre.strip() if datos.nombre is not None else None
    correo = datos.correo.strip().lower() if datos.correo is not None else None
    rol = datos.rol.strip() if datos.rol is not None else None

    if nombre is not None:
        if not nombre:
            raise ValueError("El nombre no puede estar vacío.")
        if len(nombre) > LONGITUD_MAX_TEXTO:
            raise ValueError(f"El nombre no puede superar {LONGITUD_MAX_TEXTO} caracteres.")

    if correo is not None:
        if not correo:
            raise ValueError("El correo no puede estar vacío.")
        if len(correo) > LONGITUD_MAX_TEXTO:
            raise ValueError(f"El correo no puede superar {LONGITUD_MAX_TEXTO} caracteres.")
        if not PATRON_CORREO.match(correo):
            raise ValueError("El correo no tiene un formato válido (ej. nombre@dominio.com).")
        if _correo_en_uso(db, correo, excluir_id=usuario.id):
            raise ValueError(f"Ya existe otro usuario registrado con el correo '{correo}'.")

    if datos.password is not None and len(datos.password) < LONGITUD_MIN_PASSWORD:
        raise ValueError(f"La contraseña debe tener al menos {LONGITUD_MIN_PASSWORD} caracteres.")

    if rol is not None:
        if rol not in ROLES_VALIDOS:
            raise ValueError("El rol debe ser 'Bibliotecario' o 'Lector'.")
        pierde_rol_bibliotecario = usuario.rol == ROL_BIBLIOTECARIO and rol != ROL_BIBLIOTECARIO
        if pierde_rol_bibliotecario and usuario.id == solicitante_id:
            raise ValueError("No puede cambiar su propio rol mientras tiene la sesión iniciada.")
        if pierde_rol_bibliotecario:
            total_bibliotecarios = (
                db.query(Usuario).filter(Usuario.rol == ROL_BIBLIOTECARIO).count()
            )
            if total_bibliotecarios <= 1:
                raise ValueError("El sistema debe conservar al menos un usuario Bibliotecario.")

    if nombre is not None:
        usuario.nombre = nombre
    if correo is not None:
        usuario.correo = correo
    if rol is not None:
        usuario.rol = rol
    if datos.password is not None:
        usuario.password_hash = hash_password(datos.password)

    db.commit()
    db.refresh(usuario)
    return usuario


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
        dict: resumen con ``id``, ``nombre``, ``correo`` y ``rol`` del usuario
        eliminado.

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
        raise ValueError(
            "No se puede eliminar el usuario porque tiene sanciones registradas."
        )

    resumen = {
        "id": usuario.id,
        "nombre": usuario.nombre,
        "correo": usuario.correo,
        "rol": usuario.rol,
    }

    db.delete(usuario)
    db.commit()
    return resumen
