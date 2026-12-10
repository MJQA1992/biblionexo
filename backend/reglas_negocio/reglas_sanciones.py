"""Servicio de dominio de vencimientos y sanciones administrativas.

Reglas de la HU Consultar sanciones:
    - Una sanción está "Activa" mientras su ``fecha_fin`` no haya pasado; en
      cuanto la fecha de fin queda en el pasado, pasa a "Cumplida".
    - El filtro de estado solo acepta los valores "Activa" y "Cumplida".
    - La lista se ordena por ``fecha_inicio`` ascendente: primero la sanción
      más antigua (la de creación más temprana).

Reglas de la HU Agregar sanción:
    - El motivo es obligatorio y el usuario debe existir.
    - Si se asocia un préstamo, debe existir y pertenecer al mismo usuario,
      y no puede haber otra sanción activa y vigente con el mismo motivo para
      ese préstamo.
    - La fecha de fin no puede ser anterior a hoy.
    - Toda sanción nueva se crea con fecha de inicio hoy y estado "Activa".

Reglas de la HU Modificar sanciones (Release 2):
    - La sanción debe existir; si no, se lanza LookupError.
    - Solo se modifican el motivo y la fecha de fin; el usuario y el
      préstamo no cambian (eso sería registrar otra sanción).
    - Debe indicarse al menos un campo y el motivo no puede quedar vacío.
    - La fecha de fin no puede ser anterior a la fecha de inicio.
    - Si la sanción está ligada a un préstamo, no puede quedar igual a otra
      sanción activa y vigente del mismo préstamo con el mismo motivo.
    - El estado se recalcula con la nueva fecha de fin: "Activa" si aún no
      pasó y "Cumplida" si ya pasó (permite levantarla antes o extenderla).

Reglas de la HU Eliminar sanciones (Release 2):
    - La sanción debe existir; si no, se lanza LookupError.
    - Se permite eliminar sanciones Activas o Cumplidas, para corregir
      registros hechos por error; ninguna otra tabla depende de ellas.
    - El borrado es físico y se devuelve un resumen de lo eliminado.
"""
from datetime import date
from typing import Optional
from sqlalchemy.orm import Session, joinedload
from app.entidades_bd import Ejemplar, Prestamo, Sancion, Usuario
from app.contratos_datos import SancionCreate, SancionUpdate

def sincronizar_estados(db: Session, fecha_hoy: Optional[date] = None) -> int:
    """Marca como "Cumplida" toda sanción "Activa" cuya fecha de fin ya pasó.

    Se ejecuta al arrancar el servidor (ver ``app.main``) y antes de cada
    consulta de sanciones, para que el estado almacenado coincida siempre con
    la regla de negocio. La operación es idempotente y solo escribe cuando hay
    filas que actualizar.

    Args:
        db: sesión de base de datos.
        fecha_hoy: fecha de referencia; por defecto, hoy.

    Returns:
        int: cantidad de sanciones actualizadas.
    """
    hoy = fecha_hoy or date.today()
    actualizadas = (
        db.query(Sancion)
        .filter(Sancion.estado == "Activa", Sancion.fecha_fin < hoy)
        .update({Sancion.estado: "Cumplida"}, synchronize_session=False)
    )
    if actualizadas:
        db.commit()
    return actualizadas

def consultar_vencimientos(db: Session, fecha_referencia: Optional[date] = None) -> list[dict]:
    """Obtiene los préstamos activos con la fecha límite vencida.

    Un préstamo está vencido si no se ha devuelto y su ``fecha_limite`` es
    estrictamente anterior a la fecha de referencia.

    Args:
        db: sesión de base de datos.
        fecha_referencia: fecha de corte; por defecto, hoy.

    Returns:
        list[dict]: un dict por préstamo vencido con ``prestamo``,
        ``usuario``, ``ejemplar``, ``libro`` (objetos ORM) y ``dias_atraso``
        (int), ordenados por fecha límite ascendente.
    """
    ref = fecha_referencia or date.today()
    prestamos_activos = (
        db.query(Prestamo)
        .filter(Prestamo.fecha_devolucion.is_(None))
        .order_by(Prestamo.fecha_limite.asc())
        .all()
    )
    vencidos = []
    for p in prestamos_activos:
        es_vencido = p.fecha_devolucion is None and p.fecha_limite < ref
        if es_vencido:
            dias_atraso = (ref - p.fecha_limite).days
            vencidos.append({
                "prestamo": p,
                "usuario": p.usuario,
                "ejemplar": p.ejemplar,
                "libro": p.ejemplar.libro,
                "dias_atraso": dias_atraso,
            })
    return vencidos

def agregar_sancion(db: Session, datos: SancionCreate, fecha_hoy: Optional[date] = None) -> Sancion:
    """Registra una sanción administrativa validando las reglas de negocio.

    Args:
        db: sesión de base de datos.
        datos: usuario, motivo, fecha de fin y préstamo asociado opcional.
        fecha_hoy: fecha de referencia; permite fijar "hoy" en pruebas.
            Por defecto, ``date.today()``.

    Returns:
        Sancion: sanción creada con estado "Activa".

    Raises:
        ValueError: si el motivo está vacío, el usuario o el préstamo no
            existen, el préstamo pertenece a otro usuario, ya existe una
            sanción activa y vigente duplicada o la fecha de fin es anterior
            a hoy.
    """
    hoy = fecha_hoy or date.today()
    motivo = (datos.motivo or "").strip()
    if not motivo:
        raise ValueError("El motivo de la sanción es obligatorio.")

    usuario = db.query(Usuario).filter(Usuario.id == datos.usuario_id).first()
    if not usuario:
        raise ValueError("El usuario indicado no existe.")

    # Validaciones adicionales solo cuando la sanción se liga a un préstamo.
    if datos.prestamo_id is not None:
        prestamo = db.query(Prestamo).filter(Prestamo.id == datos.prestamo_id).first()
        if not prestamo:
            raise ValueError("El préstamo asociado no existe.")
        if prestamo.usuario_id != usuario.id:
            raise ValueError("El préstamo indicado no pertenece al usuario seleccionado.")
        # Solo una sanción activa Y vigente bloquea un nuevo registro igual.
        # Las sanciones cuya fecha_fin ya pasó no cuentan como duplicadas.
        duplicada = (
            db.query(Sancion)
            .filter(
                Sancion.prestamo_id == datos.prestamo_id,
                Sancion.motivo == motivo,
                Sancion.estado == "Activa",
                Sancion.fecha_fin >= hoy,
            )
            .first()
        )
        if duplicada:
            raise ValueError("Ya existe una sanción activa para ese préstamo con el mismo motivo.")

    if datos.fecha_fin < hoy:
        raise ValueError("La fecha de fin de la sanción no puede ser anterior a hoy.")

    sancion = Sancion(
        usuario_id=usuario.id,
        prestamo_id=datos.prestamo_id,
        motivo=motivo,
        fecha_inicio=hoy,
        fecha_fin=datos.fecha_fin,
        estado="Activa",
    )
    db.add(sancion)
    db.commit()
    db.refresh(sancion)
    return sancion

def consultar_sanciones(
    db: Session,
    estado: str = "",
    usuario_id: Optional[int] = None,
    fecha_hoy: Optional[date] = None,
) -> list[Sancion]:
    """Lista las sanciones con filtros opcionales.

    Antes de consultar sincroniza los estados: toda sanción "Activa" cuya
    ``fecha_fin`` ya pasó se guarda como "Cumplida".

    Args:
        db: sesión de base de datos.
        estado: estado exacto ("Activa" o "Cumplida"); vacío = sin filtro.
        usuario_id: id del usuario; None = todos los usuarios.
        fecha_hoy: fecha de referencia; por defecto, hoy.

    Returns:
        list[Sancion]: sanciones con el usuario y el préstamo (y su ejemplar
        y libro) ya cargados, ordenadas por ``fecha_inicio`` ascendente (la
        más antigua primero); el ``id`` desempata de forma estable.

    Raises:
        ValueError: si ``estado`` no es "Activa" ni "Cumplida" (y no está
            vacío).
    """
    estado = (estado or "").strip()
    if estado and estado not in ("Activa", "Cumplida"):
        raise ValueError("El estado debe ser 'Activa' o 'Cumplida'.")

    hoy = fecha_hoy or date.today()
    sincronizar_estados(db, hoy)

    query = (
        db.query(Sancion)
        .options(
            joinedload(Sancion.usuario),
            joinedload(Sancion.prestamo)
            .joinedload(Prestamo.ejemplar)
            .joinedload(Ejemplar.libro),
        )
    )
    if estado:
        query = query.filter(Sancion.estado == estado)
    if usuario_id is not None:
        query = query.filter(Sancion.usuario_id == usuario_id)

    # Orden pedido por la HU: por fecha de inicio, de la más antigua a la más
    # reciente. El id desempata cuando dos sanciones comparten la misma fecha.
    return query.order_by(Sancion.fecha_inicio.asc(), Sancion.id.asc()).all()

def _estado_por_fecha(fecha_fin: date, hoy: date) -> str:
    """Devuelve "Activa" si la sanción sigue vigente en ``hoy``; si no, "Cumplida"."""
    return "Activa" if fecha_fin >= hoy else "Cumplida"

def modificar_sancion(db: Session, datos: SancionUpdate, fecha_hoy: Optional[date] = None) -> Sancion:
    """Modifica el motivo y/o la fecha de fin de una sanción existente.

    Valida, en este orden:
        1. La sanción existe.
        2. Se envió al menos un campo a modificar.
        3. El motivo enviado no está vacío.
        4. La fecha de fin no es anterior a la fecha de inicio.
        5. Si está ligada a un préstamo, no duplica otra sanción activa y
           vigente del mismo préstamo con el mismo motivo.
    Después recalcula el estado según la nueva fecha de fin.

    Args:
        db: sesión de base de datos.
        datos: id de la sanción y campos a modificar.
        fecha_hoy: fecha de referencia; permite fijar "hoy" en pruebas.

    Returns:
        Sancion: sanción actualizada.

    Raises:
        LookupError: si no existe una sanción con el id indicado.
        ValueError: con un mensaje descriptivo si alguna regla falla.
    """
    hoy = fecha_hoy or date.today()
    sancion = db.query(Sancion).filter(Sancion.id == datos.sancion_id).first()
    if sancion is None:
        raise LookupError(f"No existe una sanción registrada con ID {datos.sancion_id}.")

    if datos.motivo is None and datos.fecha_fin is None:
        raise ValueError("Debe indicar al menos un campo a modificar.")

    motivo = datos.motivo.strip() if datos.motivo is not None else sancion.motivo
    if not motivo:
        raise ValueError("El motivo de la sanción es obligatorio.")

    fecha_fin = datos.fecha_fin if datos.fecha_fin is not None else sancion.fecha_fin
    if fecha_fin < sancion.fecha_inicio:
        raise ValueError(
            "La fecha de fin no puede ser anterior a la fecha de inicio de la sanción."
        )

    estado = _estado_por_fecha(fecha_fin, hoy)
    if sancion.prestamo_id is not None and estado == "Activa":
        duplicada = (
            db.query(Sancion)
            .filter(
                Sancion.id != sancion.id,
                Sancion.prestamo_id == sancion.prestamo_id,
                Sancion.motivo == motivo,
                Sancion.estado == "Activa",
                Sancion.fecha_fin >= hoy,
            )
            .first()
        )
        if duplicada:
            raise ValueError("Ya existe una sanción activa para ese préstamo con el mismo motivo.")

    sancion.motivo = motivo
    sancion.fecha_fin = fecha_fin
    sancion.estado = estado
    db.commit()
    db.refresh(sancion)
    return sancion

def eliminar_sancion(db: Session, sancion_id: int) -> dict:
    """Elimina físicamente una sanción (Activa o Cumplida).

    Args:
        db: sesión de base de datos.
        sancion_id: identificador de la sanción a eliminar.

    Returns:
        dict: resumen con ``id``, ``usuario_id``, ``usuario_nombre``,
        ``prestamo_id``, ``motivo`` y ``estado`` de la sanción eliminada.

    Raises:
        LookupError: si no existe una sanción con el id indicado.
    """
    sancion = db.query(Sancion).filter(Sancion.id == sancion_id).first()
    if sancion is None:
        raise LookupError(f"No existe una sanción registrada con ID {sancion_id}.")

    resumen = {
        "id": sancion.id,
        "usuario_id": sancion.usuario_id,
        "usuario_nombre": sancion.usuario.nombre if sancion.usuario else "",
        "prestamo_id": sancion.prestamo_id,
        "motivo": sancion.motivo,
        "estado": sancion.estado,
    }
    db.delete(sancion)
    db.commit()
    return resumen
