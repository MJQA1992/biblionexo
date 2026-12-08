"""Enrutador de la épica Gestión de Usuarios.

Endpoints (prefijo ``/api/v1/usuarios``, solo rol Bibliotecario):
    GET    ""              -- HU Consultar usuario: lista y filtra usuarios.
    POST   ""              -- HU Agregar usuario: registra un usuario nuevo.
    PUT    "/{usuario_id}" -- HU Modificar usuario (Sprint 2).
    DELETE "/{usuario_id}" -- HU Eliminar usuario (Sprint 2).
"""
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.conexion_bd import get_db
from app.entidades_bd import Usuario
from app.contratos_datos import (
    UsuarioCreate,
    UsuarioCreateRequest,
    UsuarioResponse,
    UsuarioUpdate,
    UsuarioUpdateRequest,
)
from app.seguridad_acceso import require_bibliotecario
from reglas_negocio.reglas_usuarios import (
    consultar_usuarios,
    crear_usuario,
    eliminar_usuario,
    modificar_usuario,
)

router = APIRouter(prefix="/api/v1/usuarios", tags=["Usuarios"])

@router.get("", response_model=List[UsuarioResponse])
def listar_usuarios(
    q: str = "",
    rol: str = "",
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_bibliotecario),
):
    """Lista los usuarios, con filtros opcionales.

    Args:
        q: texto a buscar (parcial, sin distinguir mayúsculas) en cédula,
            nombres, apellidos o correo.
        rol: rol exacto a filtrar ("Bibliotecario" o "Lector").
        db: sesión de base de datos.
        current_user: bibliotecario autenticado (control de acceso).

    Returns:
        list[UsuarioResponse]: usuarios ordenados por id ascendente.
    """
    return consultar_usuarios(db, q=q, rol=rol)

@router.post("", response_model=UsuarioResponse, status_code=status.HTTP_201_CREATED)
def registrar_usuario(
    payload: UsuarioCreateRequest,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_bibliotecario),
):
    """Registra un usuario nuevo.

    Args:
        payload: cédula, nombres, apellidos, correo, teléfono, rol y
            contraseña inicial.
        db: sesión de base de datos.
        current_user: bibliotecario autenticado (control de acceso).

    Returns:
        UsuarioResponse: usuario creado (HTTP 201), sin datos de contraseña.

    Raises:
        HTTPException 400: si se incumple alguna regla de negocio (campos
            vacíos, cédula/teléfono no numéricos, nombres/apellidos con
            caracteres que no son letras, correo inválido, contraseña corta,
            rol inválido o usuario ya registrado).
    """
    try:
        return crear_usuario(
            db,
            UsuarioCreate(
                cedula=payload.cedula,
                nombres=payload.nombres,
                apellidos=payload.apellidos,
                correo=payload.correo,
                telefono=payload.telefono,
                rol=payload.rol,
                password=payload.password,
            ),
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

@router.put("/{usuario_id}", response_model=UsuarioResponse)
def modificar_usuario_endpoint(
    usuario_id: int,
    payload: UsuarioUpdateRequest,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_bibliotecario),
):
    """Modifica los datos personales, el rol y/o la contraseña de un usuario.

    Args:
        usuario_id: id del usuario a modificar.
        payload: campos a cambiar; los omitidos se conservan.
        db: sesión de base de datos.
        current_user: bibliotecario autenticado (control de acceso).

    Returns:
        UsuarioResponse: usuario actualizado, sin datos de contraseña.

    Raises:
        HTTPException 404: si el usuario no existe.
        HTTPException 400: si se incumple alguna regla de negocio (sin
            cambios, campos vacíos o con formato inválido, cédula o correo
            de otro usuario, contraseña corta, rol inválido o cambio de rol
            no permitido).
    """
    datos = UsuarioUpdate(
        usuario_id=usuario_id,
        cedula=payload.cedula,
        nombres=payload.nombres,
        apellidos=payload.apellidos,
        correo=payload.correo,
        telefono=payload.telefono,
        rol=payload.rol,
        password=payload.password,
    )
    try:
        return modificar_usuario(db, datos, solicitante_id=current_user.id)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

@router.delete("/{usuario_id}")
def eliminar_usuario_endpoint(
    usuario_id: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_bibliotecario),
):
    """Elimina un usuario sin préstamos ni sanciones registrados.

    Args:
        usuario_id: id del usuario a eliminar.
        db: sesión de base de datos.
        current_user: bibliotecario autenticado (control de acceso).

    Returns:
        dict: ``mensaje`` de confirmación y ``usuario`` con el resumen del
        registro eliminado.

    Raises:
        HTTPException 404: si el usuario no existe.
        HTTPException 409: si es la propia cuenta del bibliotecario o el
            usuario tiene préstamos o sanciones registrados.
    """
    try:
        eliminado = eliminar_usuario(db, usuario_id, solicitante_id=current_user.id)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    return {
        "mensaje": (
            "El usuario fue eliminado exitosamente: "
            f"{eliminado['nombre']} (C.I. {eliminado['cedula']})."
        ),
        "usuario": eliminado,
    }
