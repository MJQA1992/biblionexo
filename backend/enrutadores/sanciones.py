"""Enrutador de la épica Sanciones y Vencimientos.

Endpoints (prefijo ``/api/v1``):
    GET  /vencimientos   -- HU Consultar vencimiento (solo Bibliotecario).
    GET  /sanciones      -- HU Consultar sanciones (solo Bibliotecario).
    GET  /sanciones/mias -- Sanciones del usuario autenticado (cualquier rol).
    POST /sanciones      -- HU Agregar sanción (solo Bibliotecario).
    PUT    /sanciones/{sancion_id} -- HU Modificar sanciones (solo Bibliotecario).
    DELETE /sanciones/{sancion_id} -- HU Eliminar sanciones (solo Bibliotecario).
"""
from datetime import date
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.conexion_bd import get_db
from app.entidades_bd import Sancion, Usuario
from app.contratos_datos import (
    SancionCreate,
    SancionCreateRequest,
    SancionResponse,
    SancionUpdate,
    SancionUpdateRequest,
)
from app.seguridad_acceso import get_current_user, require_bibliotecario
from reglas_negocio.reglas_sanciones import (
    consultar_vencimientos,
    agregar_sancion,
    consultar_sanciones,
    eliminar_sancion,
    modificar_sancion,
)

router = APIRouter(prefix="/api/v1", tags=["Sanciones y Vencimientos"])

def _serializar_sancion(sancion: Sancion, hoy: date) -> dict:
    """Convierte una sanción ORM en el dict que valida ``SancionResponse``.

    Args:
        sancion: sanción con ``usuario`` y ``prestamo`` cargados.
        hoy: fecha de corte para calcular ``dias_restantes``.

    Returns:
        dict: datos planos de la sanción, incluidos el lector y el préstamo.
    """
    prestamo = sancion.prestamo
    ejemplar = prestamo.ejemplar if prestamo else None
    libro = ejemplar.libro if ejemplar else None
    return {
        "id": sancion.id,
        "usuario_id": sancion.usuario_id,
        "usuario_nombre": sancion.usuario.nombre if sancion.usuario else "",
        "usuario_cedula": sancion.usuario.cedula if sancion.usuario else "",
        "usuario_correo": sancion.usuario.correo if sancion.usuario else "",
        "prestamo_id": sancion.prestamo_id,
        "libro_titulo": libro.titulo if libro else None,
        "codigo_inventario": ejemplar.codigo_inventario if ejemplar else None,
        "motivo": sancion.motivo,
        "fecha_inicio": sancion.fecha_inicio,
        "fecha_fin": sancion.fecha_fin,
        "estado": sancion.estado,
        # Una sanción cumplida ya no tiene tiempo restante.
        "dias_restantes": (
            max(0, (sancion.fecha_fin - hoy).days)
            if sancion.estado == "Activa"
            else 0
        ),
    }

@router.get("/vencimientos")
def listar_vencimientos(
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_bibliotecario),
):
    """Lista los préstamos activos cuya fecha límite ya pasó.

    Args:
        db: sesión de base de datos.
        current_user: bibliotecario autenticado (control de acceso).

    Returns:
        dict: ``fecha_corte`` (hoy) y ``vencidos``, lista con datos del
        préstamo, usuario, ejemplar y libro y los ``dias_atraso``,
        ordenada por fecha límite ascendente (los más atrasados primero).
    """
    vencidos = consultar_vencimientos(db)
    return {
        "fecha_corte": date.today(),
        "vencidos": [
            {
                "prestamo_id": item["prestamo"].id,
                "usuario_id": item["usuario"].id,
                "usuario_nombre": item["usuario"].nombre,
                "ejemplar_id": item["ejemplar"].id,
                "codigo_inventario": item["ejemplar"].codigo_inventario,
                "libro_titulo": item["libro"].titulo,
                "fecha_prestamo": item["prestamo"].fecha_prestamo,
                "fecha_limite": item["prestamo"].fecha_limite,
                "dias_atraso": item["dias_atraso"],
            }
            for item in vencidos
        ],
    }

@router.get("/sanciones", response_model=List[SancionResponse])
def listar_sanciones(
    estado: str = "",
    usuario_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_bibliotecario),
):
    """Lista todas las sanciones, con filtros opcionales (solo Bibliotecario).

    Args:
        estado: estado exacto a filtrar ("Activa" o "Cumplida"); vacío = todos.
        usuario_id: si se indica, solo sanciones de ese usuario.
        db: sesión de base de datos.
        current_user: bibliotecario autenticado (control de acceso).

    Returns:
        list[SancionResponse]: sanciones con datos del lector y del préstamo
        asociado. Las activas van primero, con la fecha de fin más próxima al
        inicio.

    Raises:
        HTTPException 400: si el estado no es "Activa" ni "Cumplida".
    """
    try:
        sanciones = consultar_sanciones(db, estado=estado, usuario_id=usuario_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    hoy = date.today()
    return [_serializar_sancion(s, hoy) for s in sanciones]

@router.get("/sanciones/mias", response_model=List[SancionResponse])
def listar_mis_sanciones(
    estado: str = "",
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    """Lista únicamente las sanciones del usuario autenticado.

    Permite que un Lector consulte sus propias sanciones sin acceder a la
    lista administrativa completa, que sigue restringida a Bibliotecario.

    Args:
        estado: estado exacto a filtrar ("Activa" o "Cumplida"); vacío = todos.
        db: sesión de base de datos.
        current_user: usuario autenticado (cualquier rol).

    Returns:
        list[SancionResponse]: sanciones del propio usuario.

    Raises:
        HTTPException 400: si el estado no es "Activa" ni "Cumplida".
    """
    try:
        sanciones = consultar_sanciones(db, estado=estado, usuario_id=current_user.id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    hoy = date.today()
    return [_serializar_sancion(s, hoy) for s in sanciones]

@router.post("/sanciones", status_code=status.HTTP_201_CREATED)
def crear_sancion_endpoint(
    payload: SancionCreateRequest,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_bibliotecario),
):
    """Registra una sanción administrativa a un usuario.

    Args:
        payload: ``usuario_id``, ``prestamo_id`` opcional, ``motivo`` y
            ``fecha_fin``.
        db: sesión de base de datos.
        current_user: bibliotecario autenticado (control de acceso).

    Returns:
        dict: datos de la sanción creada (estado "Activa") y mensaje (HTTP 201).

    Raises:
        HTTPException 400: si el motivo está vacío, el usuario o préstamo no
            existen, el préstamo es de otro usuario, ya hay una sanción activa
            y vigente igual para ese préstamo o la fecha de fin es anterior a
            hoy.
    """
    try:
        s = agregar_sancion(
            db,
            SancionCreate(
                usuario_id=payload.usuario_id,
                prestamo_id=payload.prestamo_id,
                motivo=payload.motivo,
                fecha_fin=payload.fecha_fin,
            ),
        )
        return {
            "id": s.id,
            "usuario_id": s.usuario_id,
            "prestamo_id": s.prestamo_id,
            "motivo": s.motivo,
            "fecha_inicio": s.fecha_inicio,
            "fecha_fin": s.fecha_fin,
            "estado": s.estado,
            "mensaje": f"Sanción #{s.id} registrada exitosamente.",
        }
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

@router.put("/sanciones/{sancion_id}", response_model=SancionResponse)
def modificar_sancion_endpoint(
    sancion_id: int,
    payload: SancionUpdateRequest,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_bibliotecario),
):
    """Modifica el motivo y/o la fecha de fin de una sanción.

    Args:
        sancion_id: id de la sanción a modificar.
        payload: ``motivo`` y/o ``fecha_fin``; los omitidos se conservan.
        db: sesión de base de datos.
        current_user: bibliotecario autenticado (control de acceso).

    Returns:
        SancionResponse: sanción actualizada, con su estado recalculado.

    Raises:
        HTTPException 404: si la sanción no existe.
        HTTPException 400: si no se envió ningún campo, el motivo queda
            vacío, la fecha de fin es anterior a la de inicio o la sanción
            quedaría duplicada.
    """
    datos = SancionUpdate(
        sancion_id=sancion_id,
        motivo=payload.motivo,
        fecha_fin=payload.fecha_fin,
    )
    try:
        sancion = modificar_sancion(db, datos)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return _serializar_sancion(sancion, date.today())

@router.delete("/sanciones/{sancion_id}")
def eliminar_sancion_endpoint(
    sancion_id: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_bibliotecario),
):
    """Elimina una sanción registrada (Activa o Cumplida).

    Args:
        sancion_id: id de la sanción a eliminar.
        db: sesión de base de datos.
        current_user: bibliotecario autenticado (control de acceso).

    Returns:
        dict: ``mensaje`` de confirmación y ``sancion`` con el resumen del
        registro eliminado.

    Raises:
        HTTPException 404: si la sanción no existe.
    """
    try:
        eliminada = eliminar_sancion(db, sancion_id)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    return {
        "mensaje": (
            f"La sanción #{eliminada['id']} de {eliminada['usuario_nombre']} "
            "fue eliminada exitosamente."
        ),
        "sancion": eliminada,
    }
