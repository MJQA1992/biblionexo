# BiblioNexo — Sprint 1 MVP (Arquitectura Desacoplada Backend REST + Frontend Vistas)

Sistema Web de Gestión de Catálogo y Circulación Bibliotecaria (Equipo 57).
Reestructura el **MVP del Sprint 1 completo** (las 11 historias del Release 1 + Autenticación y Autorización por Rol + Servicios de Dominio) bajo la **arquitectura de 2 contenedores (`backend/` + `frontend/`)**.

## Estructura del Proyecto
- `backend/`: API REST modular en FastAPI + SQLAlchemy + SQLite (`app/entidades_bd.py`, `app/contratos_datos.py`, `app/seguridad_acceso.py`, `reglas_negocio/`, `enrutadores/`, `app/poblador_datos.py`) y pruebas (`tests/test_usuarios.py`).
- `frontend/`: Interfaz web desacoplada (`src/index.html`, `src/dashboard.html`, `src/controlador_vista.js`, `src/styles.css`) servida con Nginx o cualquier servidor estático, con las vistas para las **11 historias de usuario del Sprint 1**.

## Historias Implementadas (Release 1 — 11 Historias)
1. **Préstamos:** Consultar disponibilidad (`GET /api/v1/disponibilidad`), Agregar préstamo (`POST /api/v1/prestamos`), Registrar devolución (`POST /api/v1/prestamos/devolver`), Consultar préstamos (`GET /api/v1/prestamos`).
2. **Libros:** Consultar libros (`GET /api/v1/libros`), Agregar libros con ejemplares (`POST /api/v1/libros`).
3. **Usuarios:** Consultar usuario (`GET /api/v1/usuarios`), Agregar usuario (`POST /api/v1/usuarios`).
4. **Sanciones:** Consultar vencimiento (`GET /api/v1/vencimientos`), Consultar sanciones (`GET /api/v1/sanciones`), Agregar sanción (`POST /api/v1/sanciones`).

## Historias Implementadas (Release 2)
1. **Préstamos:** Modificar préstamos (`PUT /api/v1/prestamos/{id}`), Eliminar préstamos (`DELETE /api/v1/prestamos/{id}`).
2. **Usuarios:** Modificar usuario (`PUT /api/v1/usuarios/{id}`), Eliminar usuario (`DELETE /api/v1/usuarios/{id}`).
3. **Libros:** Modificar libros (`PUT /api/v1/libros/{id}`) y, adelantada del Release 3, Eliminar libros (`DELETE /api/v1/libros/{id}`).
4. **Sanciones:** Modificar sanciones (`PUT /api/v1/sanciones/{id}`), Eliminar sanciones (`DELETE /api/v1/sanciones/{id}`).

En el Sprint 2 el usuario incorpora **cédula, nombres, apellidos y teléfono**, como pide la HU Registrar Usuario. Si ya tenías una base local de una versión anterior, bórrala y vuelve a poblarla (no hay migraciones):
```bash
cd backend
rm -f biblionexo.db
.venv/bin/python -m app.poblador_datos
```

## Ejecución Local
### 1. Levantar el Backend (Puerto 8000)
```bash
cd backend
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m app.poblador_datos
.venv/bin/python -m uvicorn app.main:app --reload --port 8000
```
*(En Windows PowerShell usa `.\.venv\Scripts\python.exe`)*

### 2. Levantar el Frontend (Puerto 8080)
En otra terminal:
```bash
cd frontend/src
python3 -m http.server 8080
```
Abre `http://127.0.0.1:8080/index.html` e inicia sesión con:
- **Correo:** `biblioteca@demo.local`
- **Contraseña:** `DemoBiblioteca2026!`

### 3. Ejecutar Pruebas Automatizadas
```bash
cd backend
.venv/bin/pytest -q
```
