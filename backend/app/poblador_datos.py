"""Carga de datos de demostración (seed) de BiblioNexo.

Uso desde ``backend/``::

    python -m app.poblador_datos

Solo actúa si la tabla de usuarios está vacía (operación idempotente). Crea:
    - 3 usuarios: ``biblioteca@demo.local`` (Bibliotecario),
      ``lector@demo.local`` (Lector con sanciones) y ``lector2@demo.local``
      (Lector sin sanciones), todos con la contraseña ``DEMO_PASSWORD``.
    - 50 libros (ISBN ``DEMO-001`` a ``DEMO-050``) con 2 ejemplares cada uno
      (100 ejemplares, códigos ``DEMO-xxx-EJ01`` y ``DEMO-xxx-EJ02``).
    - 1 préstamo vencido del ejemplar ``DEMO-002-EJ01`` al lector, para
      probar la HU Consultar vencimiento.
    - 3 sanciones del lector (2 activas y 1 vencida), para probar la HU
      Consultar sanciones y sus filtros.
"""
from datetime import date, timedelta
from app.config import DEMO_PASSWORD
from app.conexion_bd import SessionLocal, Base, engine
from app.entidades_bd import Usuario, Libro, Ejemplar, Prestamo, Sancion
from app.seguridad_acceso import hash_password

def run_seed():
    """Crea las tablas si faltan y llena la base con datos de demostración.

    Si ya existe al menos un usuario, no modifica nada. Toda la carga se
    confirma en un único commit al final; la sesión se cierra siempre.
    """
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        # Idempotencia: no se duplican datos si la base ya fue inicializada.
        if db.query(Usuario).count() > 0:
            print("Base no vacía: no se modifica.")
            return

        biblio = Usuario(
            cedula="10000001",
            nombres="Bibliotecario",
            apellidos="Demo",
            correo="biblioteca@demo.local",
            telefono="02120000001",
            rol="Bibliotecario",
            password_hash=hash_password(DEMO_PASSWORD),
        )
        lector = Usuario(
            cedula="20000002",
            nombres="Lector",
            apellidos="Demo",
            correo="lector@demo.local",
            telefono="04140000002",
            rol="Lector",
            password_hash=hash_password(DEMO_PASSWORD),
        )
        # Segundo lector sin sanciones: permite demostrar el estado vacío (CA3)
        # al filtrar por un lector que no tiene sanciones.
        lector_sin_sanciones = Usuario(
            cedula="20000003",
            nombres="Lector",
            apellidos="Sin Sanciones",
            correo="lector2@demo.local",
            telefono="04140000003",
            rol="Lector",
            password_hash=hash_password(DEMO_PASSWORD),
        )
        db.add_all([biblio, lector, lector_sin_sanciones])
        # flush() envía los INSERT sin confirmar, para obtener los id generados.
        db.flush()

        # 50 títulos con categoría, autor y estante asignados de forma cíclica.
        categorias = ["Ingeniería de Software", "Algoritmos", "Bases de Datos", "Arquitectura", "Redes"]
        for i in range(1, 51):
            isbn = f"DEMO-{i:03d}"
            libro = Libro(
                isbn=isbn,
                titulo=f"Fundamentos Técnicos Volumen {i}",
                autor=f"Autor Académico {(i % 10) + 1}",
                categoria=categorias[i % len(categorias)],
            )
            db.add(libro)
            db.flush()
            # Dos ejemplares físicos por título.
            for ej_num in (1, 2):
                db.add(
                    Ejemplar(
                        codigo_inventario=f"{isbn}-EJ{ej_num:02d}",
                        libro_id=libro.id,
                        ubicacion=f"Estante {(i % 5) + 1}",
                    )
                )

        db.flush()
        # Crear un préstamo vencido de ejemplo sobre DEMO-002-EJ01 para probar Consultar Vencimientos
        ej_vencido = db.query(Ejemplar).filter(Ejemplar.codigo_inventario == "DEMO-002-EJ01").first()
        prestamo_vencido = None
        if ej_vencido:
            prestamo_vencido = Prestamo(
                usuario_id=lector.id,
                ejemplar_id=ej_vencido.id,
                fecha_prestamo=date.today() - timedelta(days=15),
                fecha_limite=date.today() - timedelta(days=5),
                fecha_devolucion=None,
            )
            db.add(prestamo_vencido)
            # flush() para obtener el id del préstamo antes de asociar la sanción.
            db.flush()

        # Sanciones de demostración: dos activas y una ya vencida. La vencida
        # se guarda como "Activa" para que el arranque/consulta la pase a
        # "Cumplida" y se pueda comprobar la regla de negocio.
        db.add_all([
            Sancion(
                usuario_id=lector.id,
                prestamo_id=prestamo_vencido.id if prestamo_vencido else None,
                motivo="Devolución tardía del ejemplar DEMO-002-EJ01",
                fecha_inicio=date.today() - timedelta(days=5),
                fecha_fin=date.today() + timedelta(days=5),
                estado="Activa",
            ),
            Sancion(
                usuario_id=lector.id,
                motivo="Uso indebido de la sala de lectura",
                fecha_inicio=date.today() - timedelta(days=1),
                fecha_fin=date.today() + timedelta(days=2),
                estado="Activa",
            ),
            Sancion(
                usuario_id=lector.id,
                motivo="Daño de un ejemplar",
                fecha_inicio=date.today() - timedelta(days=30),
                fecha_fin=date.today() - timedelta(days=10),
                estado="Activa",
            ),
        ])

        db.commit()
        print(
            "Datos de demostración creados: 3 usuarios, 50 títulos, "
            "100 ejemplares, 1 préstamo vencido y 3 sanciones."
        )
    finally:
        db.close()

if __name__ == "__main__":
    run_seed()
