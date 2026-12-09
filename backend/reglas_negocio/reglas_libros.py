"""Servicio de dominio del catálogo: alta, consulta, modificación y baja de libros.

Reglas de la HU Agregar libros:
    - ISBN, título, autor y categoría son obligatorios (se recortan espacios).
    - La cantidad de ejemplares debe estar entre 1 y 50.
    - El ISBN no puede repetirse.
    - Los ejemplares se generan automáticamente con código ``<ISBN>-EJ<nn>``.

Reglas de la HU Modificar libros (Release 2):
    - El libro debe existir; si no, se lanza LookupError.
    - Los campos enviados no pueden estar vacíos y la cantidad debe estar
      entre 1 y 50 (mismas reglas que el alta).
    - El ISBN no puede pertenecer a otro libro.
    - La cantidad total no puede ser menor que los ejemplares prestados.
    - Al reducir la cantidad solo se dan de baja ejemplares libres y sin
      historial de préstamos (la FK ``prestamos.ejemplar_id`` es RESTRICT).
    - Si cambia el ISBN, los códigos de inventario se renombran a
      ``<nuevo ISBN>-EJ<nn>`` conservando su número.
    - La ubicación enviada se aplica a todos los ejemplares del libro.

Reglas de la HU Eliminar libros (Release 3):
    - El libro debe existir; si no, se lanza LookupError.
    - No se elimina un libro con préstamos activos ni con historial de
      préstamos, para preservar la integridad referencial y la trazabilidad
      de la circulación (mismo criterio que reglas_usuarios.eliminar_usuario).
    - El borrado es físico; los ejemplares se eliminan en cascada.
"""
import re
from sqlalchemy.orm import Session
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from app.entidades_bd import Libro, Ejemplar, Prestamo
from app.contratos_datos import LibroCreate, LibroUpdate

# Rango permitido de ejemplares por título (alta y modificación).
CANTIDAD_MIN_EJEMPLARES = 1
CANTIDAD_MAX_EJEMPLARES = 50
UBICACION_POR_DEFECTO = "Sala General"

# Sufijo numérico de los códigos de inventario: "<ISBN>-EJ<nn>".
PATRON_SUFIJO_EJEMPLAR = re.compile(r"-EJ(\d+)$")


def _validar_cantidad(cantidad: int) -> None:
    if cantidad < CANTIDAD_MIN_EJEMPLARES or cantidad > CANTIDAD_MAX_EJEMPLARES:
        raise ValueError(
            f"La cantidad de ejemplares debe estar entre {CANTIDAD_MIN_EJEMPLARES} "
            f"y {CANTIDAD_MAX_EJEMPLARES}."
        )


def _numero_ejemplar(ejemplar: Ejemplar) -> int:
    """Devuelve el número ``nn`` del código ``<ISBN>-EJ<nn>`` (0 si no sigue el formato)."""
    coincidencia = PATRON_SUFIJO_EJEMPLAR.search(ejemplar.codigo_inventario or "")
    return int(coincidencia.group(1)) if coincidencia else 0


def _ids_ejemplares_con_prestamos(db: Session, libro_id: int, solo_activos: bool) -> set[int]:
    """Ids de los ejemplares del libro que tienen préstamos registrados.

    Args:
        db: sesión de base de datos.
        libro_id: libro cuyos ejemplares se revisan.
        solo_activos: si es True, solo cuenta préstamos sin devolución.

    Returns:
        set[int]: ids de ejemplares con al menos un préstamo que cumple el filtro.
    """
    query = (
        db.query(Prestamo.ejemplar_id)
        .join(Ejemplar, Prestamo.ejemplar_id == Ejemplar.id)
        .filter(Ejemplar.libro_id == libro_id)
    )
    if solo_activos:
        query = query.filter(Prestamo.fecha_devolucion.is_(None))
    return {fila[0] for fila in query.distinct().all()}


# ---------- HU Agregar libros ----------

def agregar_libro(db: Session, datos: LibroCreate) -> Libro:
    """Registra un libro y crea sus ejemplares en una sola transacción.

    Args:
        db: sesión de base de datos.
        datos: datos del libro, cantidad de ejemplares y ubicación.

    Returns:
        Libro: libro persistido, refrescado con sus ejemplares.

    Raises:
        ValueError: si falta un campo obligatorio, la cantidad está fuera
            del rango 1-50 o el ISBN ya está registrado.
    """
    # Normalización: None se trata como cadena vacía y se recortan espacios.
    isbn = (datos.isbn or "").strip()
    titulo = (datos.titulo or "").strip()
    autor = (datos.autor or "").strip()
    categoria = (datos.categoria or "").strip()
    ubicacion = (datos.ubicacion or UBICACION_POR_DEFECTO).strip()

    if not isbn or not titulo or not autor or not categoria:
        raise ValueError("ISBN, título, autor y categoría son obligatorios.")
    _validar_cantidad(datos.cantidad_ejemplares)

    existente = db.query(Libro).filter(Libro.isbn == isbn).first()
    if existente:
        raise ValueError(f"Ya existe un libro registrado con el ISBN '{isbn}'.")

    libro = Libro(isbn=isbn, titulo=titulo, autor=autor, categoria=categoria)
    db.add(libro)
    # flush() obtiene libro.id antes del commit para enlazar los ejemplares.
    db.flush()

    # Genera ejemplares numerados: <ISBN>-EJ01, <ISBN>-EJ02, ...
    for idx in range(1, datos.cantidad_ejemplares + 1):
        codigo = f"{isbn}-EJ{idx:02d}"
        ejemplar = Ejemplar(codigo_inventario=codigo, libro_id=libro.id, ubicacion=ubicacion)
        db.add(ejemplar)

    db.commit()
    db.refresh(libro)
    return libro


# ---------- HU Consultar libros ----------

def consultar_libros(db: Session, q: str = "") -> list[Libro]:
    """Busca libros en el catálogo.

    Args:
        db: sesión de base de datos.
        q: texto parcial, sin distinguir mayúsculas, que se busca en título,
            autor, ISBN o categoría. Vacío devuelve todo el catalogo.

    Returns:
        list[Libro]: libros coincidentes ordenados por id ascendente.
    """
    query = db.query(Libro)
    if q and q.strip():
        patron = f"%{q.strip()}%"
        query = query.filter(
            or_(
                Libro.titulo.ilike(patron),
                Libro.autor.ilike(patron),
                Libro.isbn.ilike(patron),
                Libro.categoria.ilike(patron),
            )
        )
    return query.order_by(Libro.id.asc()).all()


# ---------- HU Modificar libros (Release 2) ----------

def modificar_libro(db: Session, datos: LibroUpdate) -> Libro:
    """Modifica los datos bibliográficos y el inventario de un libro existente.

    Solo se cambian los campos enviados (distintos de None). Valida, en este
    orden y antes de aplicar cualquier cambio:
        1. El libro existe.
        2. Se envió al menos un campo a modificar.
        3. Ningún campo de texto enviado está vacío.
        4. La cantidad de ejemplares está entre 1 y 50.
        5. El ISBN no pertenece a otro libro.
        6. La cantidad no es menor que los ejemplares actualmente prestados.
        7. Al reducir, hay suficientes ejemplares libres y sin historial de
           préstamos para darlos de baja.

    Efectos sobre los ejemplares:
        - Aumentar la cantidad crea ejemplares numerados a continuación del
          mayor número existente.
        - Reducirla elimina primero los ejemplares de mayor número que estén
          libres y sin historial.
        - Cambiar el ISBN renombra los códigos a ``<nuevo ISBN>-EJ<nn>``.
        - La ubicación enviada se aplica a todos los ejemplares.

    Args:
        db: sesión de base de datos.
        datos: id del libro y campos a modificar.

    Returns:
        Libro: libro actualizado, refrescado con sus ejemplares.

    Raises:
        LookupError: si no existe un libro con el id indicado.
        ValueError: con un mensaje descriptivo si alguna regla falla.
    """
    libro = db.query(Libro).filter(Libro.id == datos.libro_id).first()
    if libro is None:
        raise LookupError(f"No existe un libro registrado con ID {datos.libro_id}.")

    enviados = (datos.isbn, datos.titulo, datos.autor, datos.categoria,
                datos.cantidad_ejemplares, datos.ubicacion)
    if all(v is None for v in enviados):
        raise ValueError("Debe indicar al menos un campo a modificar.")

    isbn = datos.isbn.strip() if datos.isbn is not None else None
    titulo = datos.titulo.strip() if datos.titulo is not None else None
    autor = datos.autor.strip() if datos.autor is not None else None
    categoria = datos.categoria.strip() if datos.categoria is not None else None
    ubicacion = datos.ubicacion.strip() if datos.ubicacion is not None else None
    cantidad = datos.cantidad_ejemplares

    if any(v == "" for v in (isbn, titulo, autor, categoria, ubicacion)):
        raise ValueError("Los campos enviados no pueden estar vacíos.")
    if cantidad is not None:
        _validar_cantidad(cantidad)

    if isbn is not None and isbn != libro.isbn:
        duplicado = db.query(Libro).filter(Libro.isbn == isbn, Libro.id != libro.id).first()
        if duplicado is not None:
            raise ValueError(f"Ya existe otro libro registrado con el ISBN '{isbn}'.")

    # Ejemplares ordenados por su número de inventario (EJ01, EJ02, ...).
    ejemplares = sorted(libro.ejemplares, key=lambda e: (_numero_ejemplar(e), e.id))
    total_actual = len(ejemplares)
    a_eliminar: list[Ejemplar] = []
    cantidad_a_crear = 0

    if cantidad is not None and cantidad != total_actual:
        prestados = _ids_ejemplares_con_prestamos(db, libro.id, solo_activos=True)
        if cantidad < len(prestados):
            raise ValueError(
                f"La cantidad de ejemplares ({cantidad}) no puede ser menor que los "
                f"ejemplares actualmente prestados ({len(prestados)})."
            )
        if cantidad < total_actual:
            con_historial = _ids_ejemplares_con_prestamos(db, libro.id, solo_activos=False)
            eliminables = [e for e in reversed(ejemplares) if e.id not in con_historial]
            faltan = total_actual - cantidad
            if len(eliminables) < faltan:
                raise ValueError(
                    f"No se puede reducir el libro a {cantidad} ejemplar(es): solo "
                    f"{len(eliminables)} ejemplar(es) están libres y sin historial de "
                    "préstamos para darse de baja."
                )
            a_eliminar = eliminables[:faltan]
        else:
            cantidad_a_crear = cantidad - total_actual

    # --- Todas las reglas se cumplen: se aplican los cambios. ---
    for ejemplar in a_eliminar:
        # delete-orphan: quitarlo de la colección lo elimina al confirmar.
        libro.ejemplares.remove(ejemplar)
    restantes = [e for e in ejemplares if e not in a_eliminar]
    if a_eliminar:
        db.flush()

    if titulo is not None:
        libro.titulo = titulo
    if autor is not None:
        libro.autor = autor
    if categoria is not None:
        libro.categoria = categoria

    siguiente = max((_numero_ejemplar(e) for e in restantes), default=0) + 1
    if isbn is not None and isbn != libro.isbn:
        libro.isbn = isbn
        for ejemplar in restantes:
            numero = _numero_ejemplar(ejemplar)
            if numero == 0:
                # Código sin el formato estándar: recibe el siguiente número libre.
                numero = siguiente
                siguiente += 1
            ejemplar.codigo_inventario = f"{isbn}-EJ{numero:02d}"

    if ubicacion is not None:
        for ejemplar in restantes:
            ejemplar.ubicacion = ubicacion

    ubicacion_nuevos = ubicacion or (restantes[0].ubicacion if restantes else UBICACION_POR_DEFECTO)
    for numero in range(siguiente, siguiente + cantidad_a_crear):
        libro.ejemplares.append(
            Ejemplar(codigo_inventario=f"{libro.isbn}-EJ{numero:02d}", ubicacion=ubicacion_nuevos)
        )

    try:
        db.commit()
    except IntegrityError:
        # Carrera con otra petición que registró el mismo ISBN o código.
        db.rollback()
        raise ValueError("No se pudo guardar: el ISBN o un código de inventario ya está registrado.")
    db.refresh(libro)
    return libro


# ---------- HU Eliminar libros (Release 3) ----------

def eliminar_libro(db: Session, libro_id: int) -> dict:
    """Elimina físicamente un libro sin préstamos registrados, junto con sus ejemplares.

    Reglas de negocio:
        1. El libro debe existir.
        2. No se elimina un libro con préstamos activos en alguno de sus
           ejemplares (primero se registra la devolución).
        3. No se elimina un libro con historial de préstamos, para preservar
           la integridad referencial y la trazabilidad de la circulación.

    Args:
        db: sesión de base de datos.
        libro_id: identificador del libro a eliminar.

    Returns:
        dict: resumen con ``id``, ``isbn``, ``titulo``, ``autor`` y
        ``total_ejemplares`` del libro eliminado.

    Raises:
        LookupError: si no existe un libro con el id indicado.
        ValueError: si las reglas 2 o 3 impiden la eliminación.
    """
    libro = db.query(Libro).filter(Libro.id == libro_id).first()
    if libro is None:
        raise LookupError(f"No existe un libro registrado con ID {libro_id}.")

    prestamos_activos = (
        db.query(Prestamo)
        .join(Ejemplar, Prestamo.ejemplar_id == Ejemplar.id)
        .filter(Ejemplar.libro_id == libro_id, Prestamo.fecha_devolucion.is_(None))
        .count()
    )
    if prestamos_activos:
        raise ValueError(
            f"No se puede eliminar el libro porque tiene {prestamos_activos} "
            "préstamo(s) activo(s). Registre la devolución primero."
        )

    tiene_historial = (
        db.query(Prestamo)
        .join(Ejemplar, Prestamo.ejemplar_id == Ejemplar.id)
        .filter(Ejemplar.libro_id == libro_id)
        .first()
    )
    if tiene_historial is not None:
        raise ValueError(
            "No se puede eliminar el libro porque tiene historial de préstamos registrado."
        )

    resumen = {
        "id": libro.id,
        "isbn": libro.isbn,
        "titulo": libro.titulo,
        "autor": libro.autor,
        "total_ejemplares": len(libro.ejemplares),
    }

    db.delete(libro)
    db.commit()
    return resumen
