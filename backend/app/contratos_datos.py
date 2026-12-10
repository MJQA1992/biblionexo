"""Objetos de transferencia de datos (DTO) de BiblioNexo.

El módulo define dos familias de estructuras:

1. **Dataclasses** (``*Create``): entradas de los servicios de dominio en
   ``reglas_negocio/``. No dependen de FastAPI ni de Pydantic, lo que permite
   probar la lógica de negocio de forma aislada.
2. **Modelos Pydantic** (``*Request`` / ``*Response``): validan el JSON de
   entrada de la API y serializan las respuestas. Los ``*Response`` usan
   ``from_attributes=True`` para construirse directamente desde objetos ORM.
"""
from datetime import date, datetime
from dataclasses import dataclass
from typing import Optional, List
from pydantic import BaseModel, ConfigDict

# Dataclasses originales para compatibilidad 100% con los servicios y test_sprint1.py
@dataclass
class UsuarioCreate:
    """Datos para registrar un usuario (entrada de reglas_usuarios.crear_usuario)."""
    cedula: str
    nombres: str
    apellidos: str
    correo: str
    telefono: str
    rol: str
    password: str

@dataclass
class UsuarioUpdate:
    """DTO desacoplado para modificar un usuario (entrada de reglas_usuarios.modificar_usuario).

    Los campos en ``None`` se dejan sin cambios; ``password`` solo se envía
    cuando el bibliotecario asigna una contraseña nueva.
    """

    usuario_id: int
    cedula: Optional[str] = None
    nombres: Optional[str] = None
    apellidos: Optional[str] = None
    correo: Optional[str] = None
    telefono: Optional[str] = None
    rol: Optional[str] = None
    password: Optional[str] = None

@dataclass
class LibroCreate:
    """Datos para registrar un libro y generar sus ejemplares (libros_service.agregar_libro)."""
    isbn: str
    titulo: str
    autor: str
    categoria: str
    cantidad_ejemplares: int = 1
    ubicacion: str = "Sala General"

@dataclass
class LibroUpdate:
    """DTO desacoplado para modificar un libro (entrada de reglas_libros.modificar_libro).

    Los campos en ``None`` se dejan sin cambios. ``cantidad_ejemplares`` es
    el total deseado de copias físicas y ``ubicacion`` se aplica a todos los
    ejemplares del libro.
    """

    libro_id: int
    isbn: Optional[str] = None
    titulo: Optional[str] = None
    autor: Optional[str] = None
    categoria: Optional[str] = None
    cantidad_ejemplares: Optional[int] = None
    ubicacion: Optional[str] = None

@dataclass
class PrestamoCreate:
    """Datos para registrar un préstamo; ``fecha_prestamo`` None equivale a hoy."""
    usuario_id: int
    ejemplar_id: int
    fecha_limite: date
    fecha_prestamo: Optional[date] = None

@dataclass
class PrestamoUpdate:
    """DTO desacoplado para actualizar la fecha límite de un préstamo."""

    prestamo_id: int
    fecha_limite: date

@dataclass
class SancionCreate:
    """Datos para registrar una sanción, opcionalmente ligada a un préstamo."""
    usuario_id: int
    motivo: str
    fecha_fin: date
    prestamo_id: Optional[int] = None

@dataclass
class SancionUpdate:
    """DTO desacoplado para modificar una sanción (entrada de reglas_sanciones.modificar_sancion).

    Solo se modifican el motivo y la fecha de fin; los campos en ``None`` se
    dejan sin cambios. El usuario y el préstamo no se cambian: sería otra
    sanción.
    """

    sancion_id: int
    motivo: Optional[str] = None
    fecha_fin: Optional[date] = None

# Esquemas Pydantic para peticiones y respuestas JSON de la API REST
class LoginRequest(BaseModel):
    """Cuerpo de ``POST /api/v1/login``."""
    correo: str
    password: str

class UsuarioCreateRequest(BaseModel):
    """Cuerpo de ``POST /api/v1/usuarios``; el rol por defecto es Lector."""
    cedula: str
    nombres: str
    apellidos: str
    correo: str
    telefono: str
    rol: str = "Lector"
    password: str

class UsuarioUpdateRequest(BaseModel):
    """Cuerpo de ``PUT /api/v1/usuarios/{usuario_id}``; los campos omitidos no se modifican."""

    cedula: Optional[str] = None
    nombres: Optional[str] = None
    apellidos: Optional[str] = None
    correo: Optional[str] = None
    telefono: Optional[str] = None
    rol: Optional[str] = None
    password: Optional[str] = None

class UsuarioResponse(BaseModel):
    """Representación pública de un usuario (nunca incluye la contraseña ni su hash).

    ``nombre`` es el nombre completo (propiedad de la entidad Usuario).
    """
    id: int
    cedula: str
    nombres: str
    apellidos: str
    nombre: str
    correo: str
    telefono: str
    rol: str
    creado_en: datetime
    model_config = ConfigDict(from_attributes=True)

class EjemplarResponse(BaseModel):
    """Representación de un ejemplar dentro de ``LibroResponse``."""
    id: int
    codigo_inventario: str
    libro_id: int
    ubicacion: str
    model_config = ConfigDict(from_attributes=True)

class LibroCreateRequest(BaseModel):
    """Cuerpo de ``POST /api/v1/libros``."""
    isbn: str
    titulo: str
    autor: str
    categoria: str
    cantidad_ejemplares: int = 1
    ubicacion: str = "Sala General"

class LibroUpdateRequest(BaseModel):
    """Cuerpo de ``PUT /api/v1/libros/{libro_id}``; los campos omitidos no se modifican."""

    isbn: Optional[str] = None
    titulo: Optional[str] = None
    autor: Optional[str] = None
    categoria: Optional[str] = None
    cantidad_ejemplares: Optional[int] = None
    ubicacion: Optional[str] = None

class LibroResponse(BaseModel):
    """Representación de un libro con la lista de sus ejemplares."""
    id: int
    isbn: str
    titulo: str
    autor: str
    categoria: str
    ejemplares: List[EjemplarResponse] = []
    model_config = ConfigDict(from_attributes=True)

class PrestamoCreateRequest(BaseModel):
    """Cuerpo de ``POST /api/v1/prestamos``."""
    usuario_id: int
    ejemplar_id: int
    fecha_limite: date
    fecha_prestamo: Optional[date] = None

class DevolucionRequest(BaseModel):
    """Cuerpo de ``POST /api/v1/prestamos/devolver``; sin fecha se usa la de hoy."""
    prestamo_id: int
    fecha_devolucion: Optional[date] = None

class PrestamoUpdateRequest(BaseModel):
    """Contrato HTTP para modificar el plazo de un préstamo activo."""

    fecha_limite: date

class SancionCreateRequest(BaseModel):
    """Cuerpo de ``POST /api/v1/sanciones``."""
    usuario_id: int
    prestamo_id: Optional[int] = None
    motivo: str
    fecha_fin: date

class SancionUpdateRequest(BaseModel):
    """Cuerpo de ``PUT /api/v1/sanciones/{sancion_id}``; los campos omitidos no se modifican."""

    motivo: Optional[str] = None
    fecha_fin: Optional[date] = None

class SancionResponse(BaseModel):
    """Representación de una sanción en las consultas de la API.

    Incluye los datos del lector y del préstamo asociado (si existe) para que
    el frontend pueda pintar la tabla y el detalle completo sin peticiones
    adicionales.
    """

    id: int
    usuario_id: int
    usuario_nombre: str
    usuario_cedula: str
    usuario_correo: str
    prestamo_id: Optional[int] = None
    libro_titulo: Optional[str] = None
    codigo_inventario: Optional[str] = None
    motivo: str
    fecha_inicio: date
    fecha_fin: date
    estado: str
    dias_restantes: int
