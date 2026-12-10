const API_URL = window.BIBLIONEXO_API_URL || "http://127.0.0.1:8000/api/v1";
const currentUser = JSON.parse(localStorage.getItem("biblionexo_user") || "null");

if (!currentUser || !currentUser.access_token) {
    window.location.href = "index.html";
} else {
    document.getElementById("user-badge").innerText = `${currentUser.nombre} (${currentUser.rol})`;
}

function authHeaders() {
    return {
        "Content-Type": "application/json",
        "Authorization": `Bearer ${currentUser.access_token}`
    };
}

function showFeedback(okMsg, errMsg) {
    const okEl = document.getElementById("global-ok");
    const errEl = document.getElementById("global-err");
    okEl.style.display = okMsg ? "block" : "none";
    okEl.innerText = okMsg || "";
    errEl.style.display = errMsg ? "block" : "none";
    errEl.innerText = errMsg || "";
}

function logout() {
    localStorage.removeItem("biblionexo_user");
    window.location.href = "index.html";
}

function switchTab(evt, secId) {
    showFeedback(null, null);
    document.querySelectorAll(".tab-section").forEach(el => el.classList.remove("active"));
    document.querySelectorAll(".nav-tabs button").forEach(el => el.classList.remove("active"));
    document.getElementById(secId).classList.add("active");
    evt.currentTarget.classList.add("active");

    if (secId === "sec-prestamos") cargarPrestamos();
    if (secId === "sec-libros") cargarLibros();
    if (secId === "sec-usuarios") cargarUsuarios();
    if (secId === "sec-vencimientos") cargarVencimientos();
    if (secId === "sec-sanciones") cargarSanciones();
}

// 1. Disponibilidad
async function buscarDisponibilidad(event) {
    event.preventDefault();
    showFeedback(null, null);
    const criterio = document.getElementById("disp-criterio").value.trim();
    const cont = document.getElementById("disp-resultados");
    cont.innerHTML = "";
    try {
        const res = await fetch(`${API_URL}/disponibilidad?criterio=${encodeURIComponent(criterio)}`, {
            headers: authHeaders()
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Error al consultar disponibilidad");

        if (data.mensaje) {
            cont.innerHTML = `<div class="card"><p><strong>${data.mensaje}</strong></p></div>`;
            return;
        }
        cont.innerHTML = data.libros.map(item => {
            let estadoHtml = "";
            if (item.sin_ejemplares) {
                estadoHtml = `<p><strong>Sin ejemplares registrados</strong></p>`;
            } else {
                const banner = item.disponibles === 0
                    ? `<p class="alert-err">No hay ejemplares disponibles para este título.</p>`
                    : `<p class="alert-ok">Ejemplares disponibles: ${item.disponibles} de ${item.total_ejemplares}</p>`;
                const filas = item.ejemplares.map(ej => `
                    <tr>
                        <td>${ej.id}</td>
                        <td>${ej.codigo_inventario}</td>
                        <td>${ej.ubicacion}</td>
                        <td><span class="${ej.disponible ? 'badge-disp' : 'badge-prest'}">${ej.estado}</span></td>
                    </tr>
                `).join("");
                estadoHtml = `${banner}
                    <table>
                        <thead><tr><th>ID Ejemplar</th><th>Código Inventario</th><th>Ubicación</th><th>Estado</th></tr></thead>
                        <tbody>${filas}</tbody>
                    </table>`;
            }
            return `<div class="card">
                <h3>${item.titulo} <small>(${item.isbn})</small></h3>
                <p>Autor: ${item.autor} · Categoría: ${item.categoria}</p>
                ${estadoHtml}
            </div>`;
        }).join("");
    } catch (err) {
        showFeedback(null, err.message);
    }
}

// 2. Préstamos y Devoluciones
async function cargarPrestamos() {
    const soloActivos = document.getElementById("prest-solo-activos").checked;
    const res = await fetch(`${API_URL}/prestamos?solo_activos=${soloActivos}`, { headers: authHeaders() });
    const data = await res.json();
    if (!res.ok) return showFeedback(null, data.detail || "Error al cargar préstamos");
    const tbody = document.getElementById("tabla-prestamos");
    tbody.innerHTML = data.map(p => `
        <tr>
            <td>#${p.id}</td>
            <td>#${p.usuario_id} (${p.usuario_nombre})</td>
            <td>#${p.ejemplar_id} (${p.codigo_inventario} — ${p.libro_titulo})</td>
            <td>${p.fecha_prestamo}</td>
            <td>${p.fecha_limite}</td>
            <td>${p.fecha_devolucion || "Activo"}</td>
            <td>
                ${!p.fecha_devolucion ? `<button type="button" onclick="prepararModificacionPrestamo(${p.id}, '${p.fecha_limite}')">Modificar plazo</button>` : ""}
                <button type="button" onclick="eliminarPrestamo(${p.id})">Eliminar</button>
            </td>
        </tr>
    `).join("");
}

async function crearPrestamo(event) {
    event.preventDefault();
    showFeedback(null, null);
    const payload = {
        usuario_id: parseInt(document.getElementById("prest-usuario").value, 10),
        ejemplar_id: parseInt(document.getElementById("prest-ejemplar").value, 10),
        fecha_limite: document.getElementById("prest-limite").value
    };
    const res = await fetch(`${API_URL}/prestamos`, {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify(payload)
    });
    const data = await res.json();
    if (!res.ok) return showFeedback(null, data.detail || "Error al registrar préstamo");
    showFeedback(data.mensaje, null);
    cargarPrestamos();
}

async function devolverPrestamo(event) {
    event.preventDefault();
    showFeedback(null, null);
    const payload = {
        prestamo_id: parseInt(document.getElementById("dev-prestamo").value, 10)
    };
    const res = await fetch(`${API_URL}/prestamos/devolver`, {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify(payload)
    });
    const data = await res.json();
    if (!res.ok) return showFeedback(null, data.detail || "Error al registrar devolución");
    showFeedback(data.mensaje, null);
    cargarPrestamos();
}

/**
 * Precarga el formulario de modificación con el ID y la fecha límite actual
 * del préstamo seleccionado desde la tabla.
 */
function prepararModificacionPrestamo(prestamoId, fechaLimiteActual) {
    const inputId = document.getElementById("mod-prestamo-id");
    const inputFecha = document.getElementById("mod-fecha-limite");
    inputId.value = prestamoId;
    inputFecha.value = String(fechaLimiteActual || "").slice(0, 10);
    inputFecha.scrollIntoView({ behavior: "smooth", block: "center" });
    inputFecha.focus();
}

/**
 * Envía la actualización de la fecha límite de un préstamo activo (PUT).
 */
async function modificarPrestamo(event) {
    event.preventDefault();
    showFeedback(null, null);

    const prestamoId = parseInt(document.getElementById("mod-prestamo-id").value, 10);
    const fechaLimite = document.getElementById("mod-fecha-limite").value;

    if (!prestamoId || !fechaLimite) {
        showFeedback(null, "Debe indicar el ID del préstamo y la nueva fecha límite.");
        return;
    }

    try {
        const res = await fetch(`${API_URL}/prestamos/${prestamoId}`, {
            method: "PUT",
            headers: authHeaders(),
            body: JSON.stringify({ fecha_limite: fechaLimite })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "No se pudo modificar el préstamo.");

        showFeedback(`Plazo del préstamo #${data.id} actualizado al ${data.fecha_limite}.`, null);
        document.getElementById("form-modificar-prestamo").reset();
        await cargarPrestamos();
    } catch (err) {
        showFeedback(null, err.message);
    }
}

/**
 * Solicita confirmación y elimina físicamente un préstamo sin sanciones (DELETE).
 */
async function eliminarPrestamo(prestamoId) {
    showFeedback(null, null);

    const confirmado = window.confirm(
        `¿Seguro que desea eliminar el préstamo #${prestamoId}? Esta acción no se puede deshacer.`
    );
    if (!confirmado) return;

    try {
        const res = await fetch(`${API_URL}/prestamos/${prestamoId}`, {
            method: "DELETE",
            headers: authHeaders()
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "No se pudo eliminar el préstamo.");

        showFeedback(data.mensaje || `Préstamo #${prestamoId} eliminado correctamente.`, null);
        await cargarPrestamos();
    } catch (err) {
        showFeedback(null, err.message);
    }
}

/**
 * Solicita confirmación y elimina físicamente un préstamo sin sanciones (DELETE).
 */
async function eliminarPrestamo(prestamoId) {
    showFeedback(null, null);

    const confirmado = window.confirm(
        `¿Seguro que desea eliminar el préstamo #${prestamoId}? Esta acción no se puede deshacer.`
    );
    if (!confirmado) {
        return;
    }

    try {
        const res = await fetch(`${API_URL}/prestamos/${prestamoId}`, {
            method: "DELETE",
            headers: authHeaders(),
        });

        const data = await res.json();
        if (!res.ok) {
            throw new Error(data.detail || "No se pudo eliminar el préstamo.");
        }

        showFeedback(
            data.mensaje || `Préstamo #${prestamoId} eliminado correctamente.`,
            null
        );
        await cargarPrestamos();
    } catch (err) {
        showFeedback(null, err.message);
    }
}
// 3. Libros
// Últimos libros listados, por id; permite precargar el modal de edición y
// la confirmación de borrado sin incrustar datos en atributos onclick.
const librosListados = new Map();

// Campos del modal "Modificar Libro": clave del API -> id del input.
const CAMPOS_MODAL_LIBRO = {
    isbn: "mod-lib-isbn",
    titulo: "mod-lib-titulo",
    autor: "mod-lib-autor",
    categoria: "mod-lib-categoria",
    cantidad_ejemplares: "mod-lib-cantidad",
    ubicacion: "mod-lib-ubicacion"
};

// Valores con los que se precargó el modal; solo se envían los que cambian.
let libroEnEdicion = null;

/** Escapa texto para insertarlo de forma segura mediante innerHTML. */
function escaparHtml(valor) {
    const entidades = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
    return String(valor ?? "").replace(/[&<>"']/g, c => entidades[c]);
}

/** Texto actual del buscador del catálogo, para recargar sin perder el filtro. */
function filtroLibrosActual() {
    return document.getElementById("lib-q").value;
}

async function cargarLibros(q = "") {
    const res = await fetch(`${API_URL}/libros?q=${encodeURIComponent(q)}`, { headers: authHeaders() });
    const data = await res.json();
    if (!res.ok) return showFeedback(null, data.detail || "Error al cargar libros");
    librosListados.clear();
    data.forEach(l => librosListados.set(l.id, l));
    const tbody = document.getElementById("tabla-libros");
    if (!data.length) {
        tbody.innerHTML = `<tr><td colspan="7">No se encontraron libros en el catálogo.</td></tr>`;
        return;
    }
    tbody.innerHTML = data.map(l => `
        <tr>
            <td>${l.id}</td>
            <td>${escaparHtml(l.isbn)}</td>
            <td>${escaparHtml(l.titulo)}</td>
            <td>${escaparHtml(l.autor)}</td>
            <td>${escaparHtml(l.categoria)}</td>
            <td>${(l.ejemplares || []).length}</td>
            <td>
                <div class="acciones-tabla">
                    <button type="button" class="btn-secundario" onclick="abrirModalEditarLibro(${l.id})">Editar</button>
                    <button type="button" class="btn-peligro" onclick="eliminarLibro(${l.id})">Eliminar</button>
                </div>
            </td>
        </tr>
    `).join("");
}

function filtrarLibros(event) {
    event.preventDefault();
    cargarLibros(filtroLibrosActual());
}

async function crearLibro(event) {
    event.preventDefault();
    showFeedback(null, null);
    const payload = {
        isbn: document.getElementById("lib-isbn").value,
        titulo: document.getElementById("lib-titulo").value,
        autor: document.getElementById("lib-autor").value,
        categoria: document.getElementById("lib-categoria").value,
        cantidad_ejemplares: parseInt(document.getElementById("lib-cantidad").value, 10),
        ubicacion: document.getElementById("lib-ubicacion").value
    };
    const res = await fetch(`${API_URL}/libros`, {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify(payload)
    });
    const data = await res.json();
    if (!res.ok) return showFeedback(null, data.detail || "Error al guardar libro");
    showFeedback(`Libro '${data.titulo}' registrado con ${(data.ejemplares || []).length} ejemplares.`, null);
    cargarLibros();
}

/** Muestra (o limpia, con null) el error dentro del modal de edición. */
function mostrarErrorModalLibro(mensaje) {
    const el = document.getElementById("mod-lib-error");
    el.style.display = mensaje ? "block" : "none";
    el.innerText = mensaje || "";
}

/**
 * HU Modificar libros: abre el modal precargado con los datos actuales del
 * libro seleccionado en la tabla del catálogo.
 */
function abrirModalEditarLibro(libroId) {
    const libro = librosListados.get(libroId);
    if (!libro) return;
    showFeedback(null, null);
    mostrarErrorModalLibro(null);

    const ejemplares = libro.ejemplares || [];
    libroEnEdicion = {
        id: libro.id,
        isbn: libro.isbn,
        titulo: libro.titulo,
        autor: libro.autor,
        categoria: libro.categoria,
        cantidad_ejemplares: ejemplares.length,
        // La ubicación se aplica a todos los ejemplares; se precarga la del primero.
        ubicacion: ejemplares.length ? ejemplares[0].ubicacion : "Sala General"
    };
    document.getElementById("mod-lib-id").value = libro.id;
    Object.entries(CAMPOS_MODAL_LIBRO).forEach(([campo, inputId]) => {
        document.getElementById(inputId).value = libroEnEdicion[campo];
    });
    document.getElementById("mod-lib-etiqueta").innerText = `(ID #${libro.id})`;

    document.getElementById("modal-editar-libro").showModal();
    document.getElementById("mod-lib-titulo").focus();
}

function cerrarModalEditarLibro() {
    document.getElementById("modal-editar-libro").close();
}

/**
 * HU Modificar libros: valida el formulario del modal y envía por PUT solo
 * los campos que cambiaron. En éxito cierra el modal y recarga la tabla; en
 * error muestra el mensaje del backend dentro del propio modal.
 */
async function modificarLibro(event) {
    event.preventDefault();
    mostrarErrorModalLibro(null);
    if (!libroEnEdicion) return;

    const payload = {};
    for (const [campo, inputId] of Object.entries(CAMPOS_MODAL_LIBRO)) {
        const crudo = document.getElementById(inputId).value;
        let valor;
        if (campo === "cantidad_ejemplares") {
            valor = Number(crudo);
            if (!Number.isInteger(valor) || valor < 1 || valor > 50) {
                return mostrarErrorModalLibro("La cantidad de ejemplares debe estar entre 1 y 50.");
            }
        } else {
            valor = crudo.trim();
            if (!valor) return mostrarErrorModalLibro("Todos los campos son obligatorios.");
        }
        if (valor !== libroEnEdicion[campo]) payload[campo] = valor;
    }
    if (!Object.keys(payload).length) {
        return mostrarErrorModalLibro("No hay cambios para guardar.");
    }

    const botonGuardar = document.getElementById("mod-lib-guardar");
    botonGuardar.disabled = true;
    try {
        const res = await fetch(`${API_URL}/libros/${libroEnEdicion.id}`, {
            method: "PUT",
            headers: authHeaders(),
            body: JSON.stringify(payload)
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "No se pudo modificar el libro.");

        cerrarModalEditarLibro();
        showFeedback(
            `El libro '${data.titulo}' fue modificado exitosamente (${(data.ejemplares || []).length} ejemplares).`,
            null
        );
        await cargarLibros(filtroLibrosActual());
    } catch (err) {
        mostrarErrorModalLibro(err.message);
    } finally {
        botonGuardar.disabled = false;
    }
}

// Limpieza al cerrar el modal por cualquier vía (botón, Esc o clic fuera).
const modalEditarLibro = document.getElementById("modal-editar-libro");
modalEditarLibro.addEventListener("close", () => {
    libroEnEdicion = null;
    document.getElementById("form-modificar-libro").reset();
    mostrarErrorModalLibro(null);
});
modalEditarLibro.addEventListener("click", event => {
    if (event.target === modalEditarLibro) cerrarModalEditarLibro();
});

/**
 * HU Eliminar libros: pide confirmación y elimina un libro sin préstamos
 * registrados (DELETE). Los errores 404/409 se muestran tal como los
 * describe el backend.
 */
async function eliminarLibro(libroId) {
    showFeedback(null, null);

    const libro = librosListados.get(libroId);
    const etiqueta = libro
        ? `'${libro.titulo}' (ISBN ${libro.isbn}) y sus ${(libro.ejemplares || []).length} ejemplar(es)`
        : `#${libroId}`;
    const confirmado = window.confirm(
        `¿Seguro que desea eliminar el libro ${etiqueta}? Esta acción no se puede deshacer.`
    );
    if (!confirmado) return;

    try {
        const res = await fetch(`${API_URL}/libros/${libroId}`, {
            method: "DELETE",
            headers: authHeaders()
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "No se pudo eliminar el libro.");

        showFeedback(data.mensaje || `Libro #${libroId} eliminado correctamente.`, null);
        await cargarLibros(filtroLibrosActual());
    } catch (err) {
        showFeedback(null, err.message);
    }
}

// 4. Usuarios
// Últimos usuarios listados, por id; permite precargar el formulario de
// modificación sin incrustar datos personales en atributos onclick.
const usuariosListados = new Map();

// Reglas de formato de la HU Registrar Usuario. Son las mismas que valida
// el backend (reglas_usuarios.py); aquí solo sirven para avisar junto al
// campo antes de enviar (CA3). El backend siempre vuelve a validar.
const SOLO_NUMEROS = /^\d+$/;
const SOLO_LETRAS = /^[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+( [A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+)*$/;
const FORMATO_CORREO = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
const REGLAS_USUARIO = {
    cedula: v => SOLO_NUMEROS.test(v) ? "" : "La cédula debe contener únicamente números.",
    nombres: v => SOLO_LETRAS.test(v) ? "" : "Los nombres deben contener únicamente letras.",
    apellidos: v => SOLO_LETRAS.test(v) ? "" : "Los apellidos deben contener únicamente letras.",
    correo: v => FORMATO_CORREO.test(v) ? "" : "El correo debe tener el formato usuario@dominio.",
    telefono: v => SOLO_NUMEROS.test(v) ? "" : "El teléfono debe contener únicamente números.",
    password: v => v.length >= 8 ? "" : "La contraseña debe tener al menos 8 caracteres."
};

/** Lee un campo del formulario; los textos se normalizan como en el backend. */
function leerCampoUsuario(prefijo, campo) {
    const valor = document.getElementById(`${prefijo}-${campo}`).value;
    return campo === "password" ? valor : valor.trim().replace(/\s+/g, " ");
}

/** Muestra (o limpia, con mensaje vacío) el error en rojo junto al campo. */
function marcarCampo(prefijo, campo, mensaje) {
    const input = document.getElementById(`${prefijo}-${campo}`);
    document.getElementById(`${prefijo}-${campo}-error`).innerText = mensaje;
    input.classList.toggle("campo-invalido", Boolean(mensaje));
}

/**
 * Valida los campos de un formulario de usuario y marca los inválidos.
 * Con ``obligatorios`` (Agregar) un campo vacío es un error; sin él
 * (Modificar) los vacíos se omiten porque no se modifican.
 * Devuelve los datos válidos o null si hay algún error.
 */
function validarFormularioUsuario(prefijo, obligatorios) {
    const datos = {};
    let valido = true;
    Object.keys(REGLAS_USUARIO).forEach(campo => {
        const valor = leerCampoUsuario(prefijo, campo);
        let mensaje = "";
        if (!valor) {
            if (obligatorios) mensaje = "Este campo es obligatorio.";
        } else {
            mensaje = REGLAS_USUARIO[campo](valor);
            if (!mensaje) datos[campo] = valor;
        }
        marcarCampo(prefijo, campo, mensaje);
        if (mensaje) valido = false;
    });
    return valido ? datos : null;
}

function limpiarErroresUsuario(prefijo) {
    Object.keys(REGLAS_USUARIO).forEach(campo => marcarCampo(prefijo, campo, ""));
}

async function cargarUsuarios(q = "") {
    const res = await fetch(`${API_URL}/usuarios?q=${encodeURIComponent(q)}`, { headers: authHeaders() });
    const data = await res.json();
    if (!res.ok) return showFeedback(null, data.detail || "Error al cargar usuarios");
    usuariosListados.clear();
    data.forEach(u => usuariosListados.set(u.id, u));
    const tbody = document.getElementById("tabla-usuarios");
    tbody.innerHTML = data.map(u => `
        <tr>
            <td>${u.id}</td>
            <td>${u.cedula}</td>
            <td>${u.nombre}</td>
            <td>${u.correo}</td>
            <td>${u.telefono}</td>
            <td>${u.rol}</td>
            <td>
                <button type="button" onclick="prepararModificacionUsuario(${u.id})">Modificar</button>
                ${u.id !== currentUser.id ? `<button type="button" onclick="eliminarUsuario(${u.id})">Eliminar</button>` : ""}
            </td>
        </tr>
    `).join("");
}

function filtrarUsuarios(event) {
    event.preventDefault();
    cargarUsuarios(document.getElementById("usu-q").value);
}

/**
 * HU Registrar Usuario: valida junto a cada campo (CA3), envía el POST y
 * muestra la notificación de éxito (CA1) o el error del backend (CA2).
 */
async function crearUsuario(event) {
    event.preventDefault();
    showFeedback(null, null);
    const datos = validarFormularioUsuario("usu", true);
    if (!datos) {
        showFeedback(null, "Corrija los campos marcados en rojo.");
        return;
    }
    datos.rol = document.getElementById("usu-rol").value;

    const res = await fetch(`${API_URL}/usuarios`, {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify(datos)
    });
    const data = await res.json();
    if (!res.ok) return showFeedback(null, data.detail || "Error al registrar usuario");
    showFeedback(`El usuario fue registrado exitosamente (ID #${data.id}).`, null);
    document.getElementById("form-agregar-usuario").reset();
    limpiarErroresUsuario("usu");
    cargarUsuarios();
}

/**
 * Precarga el formulario de modificación con los datos actuales del usuario
 * seleccionado desde la tabla.
 */
function prepararModificacionUsuario(usuarioId) {
    const usuario = usuariosListados.get(usuarioId);
    if (!usuario) return;
    limpiarErroresUsuario("mod-usu");
    marcarCampo("mod-usu", "id", "");
    document.getElementById("mod-usu-id").value = usuario.id;
    ["cedula", "nombres", "apellidos", "correo", "telefono"].forEach(campo => {
        document.getElementById(`mod-usu-${campo}`).value = usuario[campo];
    });
    document.getElementById("mod-usu-rol").value = usuario.rol;
    document.getElementById("mod-usu-password").value = "";
    const inputNombres = document.getElementById("mod-usu-nombres");
    inputNombres.scrollIntoView({ behavior: "smooth", block: "center" });
    inputNombres.focus();
}

/**
 * HU Modificar Usuario: envía los cambios (PUT). Solo se incluyen los campos
 * con valor, de modo que los vacíos se conservan en el servidor.
 */
async function modificarUsuario(event) {
    event.preventDefault();
    showFeedback(null, null);

    const usuarioId = parseInt(document.getElementById("mod-usu-id").value, 10);
    marcarCampo("mod-usu", "id", usuarioId ? "" : "Indique el ID del usuario a modificar.");
    const payload = validarFormularioUsuario("mod-usu", false);
    if (!usuarioId || !payload) {
        showFeedback(null, "Corrija los campos marcados en rojo.");
        return;
    }
    const rol = document.getElementById("mod-usu-rol").value;
    if (rol) payload.rol = rol;
    if (!Object.keys(payload).length) {
        showFeedback(null, "Debe indicar al menos un campo a modificar.");
        return;
    }

    try {
        const res = await fetch(`${API_URL}/usuarios/${usuarioId}`, {
            method: "PUT",
            headers: authHeaders(),
            body: JSON.stringify(payload)
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "No se pudo modificar el usuario.");

        if (data.id === currentUser.id) {
            // Mantiene la cabecera y la sesión guardada al día si el
            // bibliotecario edita sus propios datos.
            currentUser.nombre = data.nombre;
            currentUser.correo = data.correo;
            localStorage.setItem("biblionexo_user", JSON.stringify(currentUser));
            document.getElementById("user-badge").innerText = `${currentUser.nombre} (${currentUser.rol})`;
        }
        showFeedback(`El usuario fue modificado exitosamente: ${data.nombre} (ID #${data.id}).`, null);
        document.getElementById("form-modificar-usuario").reset();
        limpiarErroresUsuario("mod-usu");
        await cargarUsuarios(document.getElementById("usu-q").value);
    } catch (err) {
        showFeedback(null, err.message);
    }
}

/**
 * HU Eliminar Usuario: pide confirmación y elimina un usuario sin
 * préstamos ni sanciones (DELETE).
 */
async function eliminarUsuario(usuarioId) {
    showFeedback(null, null);

    const usuario = usuariosListados.get(usuarioId);
    const etiqueta = usuario ? `${usuario.nombre} (C.I. ${usuario.cedula})` : `#${usuarioId}`;
    const confirmado = window.confirm(
        `¿Seguro que desea eliminar al usuario ${etiqueta}? Esta acción no se puede deshacer.`
    );
    if (!confirmado) return;

    try {
        const res = await fetch(`${API_URL}/usuarios/${usuarioId}`, {
            method: "DELETE",
            headers: authHeaders()
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "No se pudo eliminar el usuario.");

        showFeedback(data.mensaje || `Usuario #${usuarioId} eliminado correctamente.`, null);
        await cargarUsuarios(document.getElementById("usu-q").value);
    } catch (err) {
        showFeedback(null, err.message);
    }
}

// 5. Vencimientos
async function cargarVencimientos() {
    const res = await fetch(`${API_URL}/vencimientos`, { headers: authHeaders() });
    const data = await res.json();
    if (!res.ok) return showFeedback(null, data.detail || "Error al cargar vencimientos");
    document.getElementById("venc-fecha-corte").innerText = `(Fecha de corte: ${data.fecha_corte})`;
    const tbody = document.getElementById("tabla-vencimientos");
    if (!data.vencidos.length) {
        tbody.innerHTML = `<tr><td colspan="6">No existen préstamos vencidos pendientes de devolución.</td></tr>`;
        return;
    }
    tbody.innerHTML = data.vencidos.map(v => `
        <tr>
            <td>#${v.prestamo_id}</td>
            <td>#${v.usuario_id} — ${v.usuario_nombre}</td>
            <td>${v.libro_titulo} (${v.codigo_inventario})</td>
            <td>${v.fecha_prestamo}</td>
            <td>${v.fecha_limite}</td>
            <td><strong>${v.dias_atraso} días</strong></td>
        </tr>
    `).join("");
}

// 6. Sanciones
let sancionesListadas = new Map();

function esBibliotecario() {
    return Boolean(currentUser && currentUser.rol === "Bibliotecario");
}

/** Muestra el modo Bibliotecario o el modo Lector según el rol de la sesión. */
function configurarModoSanciones() {
    const modoBiblio = document.getElementById("sanciones-modo-bibliotecario");
    const modoLector = document.getElementById("sanciones-modo-lector");
    if (!modoBiblio || !modoLector) return;
    modoBiblio.style.display = esBibliotecario() ? "" : "none";
    modoLector.style.display = esBibliotecario() ? "none" : "";
}

/** Rellena el filtro de lector con los usuarios de rol Lector. */
async function cargarLectoresFiltro() {
    const select = document.getElementById("sanc-filtro-usuario");
    if (!select) return;
    try {
        const res = await fetch(`${API_URL}/usuarios?rol=Lector`, { headers: authHeaders() });
        const data = await res.json();
        if (!res.ok) return;
        const actual = select.value;
        select.innerHTML = `<option value="">Todos los lectores</option>` +
            data.map(u => `<option value="${u.id}">${escaparHtml(u.nombre)} (C.I. ${escaparHtml(u.cedula)})</option>`).join("");
        select.value = actual;
    } catch (_) {
        // Si falla la carga de lectores, el filtro por estado sigue disponible.
    }
}

function filtrosSanciones() {
    return {
        usuario: document.getElementById("sanc-filtro-usuario")?.value || "",
        estado: document.getElementById("sanc-filtro-estado")?.value || ""
    };
}

/** Carga la lista completa (Bibliotecario) o solo las propias (Lector). */
async function cargarSanciones() {
    configurarModoSanciones();
    if (!esBibliotecario()) {
        return cargarMisSanciones();
    }

    await cargarLectoresFiltro();
    const { usuario, estado } = filtrosSanciones();
    const params = new URLSearchParams();
    if (usuario) params.set("usuario_id", usuario);
    if (estado) params.set("estado", estado);
    const url = `${API_URL}/sanciones${params.toString() ? `?${params.toString()}` : ""}`;
    const res = await fetch(url, { headers: authHeaders() });
    const data = await res.json();
    if (!res.ok) return showFeedback(null, data.detail || "Error al cargar sanciones");
    renderizarSanciones(data, "tabla-sanciones", true);
}

async function cargarMisSanciones() {
    const res = await fetch(`${API_URL}/sanciones/mias`, { headers: authHeaders() });
    const data = await res.json();
    if (!res.ok) return showFeedback(null, data.detail || "Error al cargar sus sanciones");
    renderizarSanciones(data, "tabla-mis-sanciones", false);
}

/**
 * Pinta una tabla de sanciones. Las activas se resaltan (CA1) y, si no hay
 * resultados, se muestra el mensaje exacto de CA3 en lugar de una tabla vacía.
 */
function renderizarSanciones(sanciones, tbodyId, mostrarLector) {
    const tbody = document.getElementById(tbodyId);
    if (!tbody) return;
    sancionesListadas = new Map(sanciones.map(s => [s.id, s]));
    const columnas = mostrarLector ? 8 : 7;
    if (!sanciones.length) {
        tbody.innerHTML = `<tr><td colspan="${columnas}">No se encontraron sanciones</td></tr>`;
        return;
    }
    tbody.innerHTML = sanciones.map(s => {
        const activa = s.estado === "Activa";
        const badge = activa
            ? `<span class="badge-estado badge-activa">Activa</span>`
            : `<span class="badge-estado badge-cumplida">Cumplida</span>`;
        const dias = activa ? `${s.dias_restantes} día(s)` : "—";
        const lector = mostrarLector
            ? `<td>#${s.usuario_id} — ${escaparHtml(s.usuario_nombre)}<br><small>C.I. ${escaparHtml(s.usuario_cedula)}</small></td>`
            : "";
        return `<tr${activa ? ' class="fila-sancion-activa"' : ""}>
            <td>#${s.id}</td>
            ${lector}
            <td>${escaparHtml(s.motivo)}</td>
            <td>${s.fecha_inicio}</td>
            <td>${s.fecha_fin}</td>
            <td>${badge}</td>
            <td>${dias}</td>
            <td>
                <div class="acciones-tabla">
                    <button type="button" class="btn-secundario" onclick="mostrarDetalleSancion(${s.id})">Ver detalle</button>
                    ${mostrarLector ? `<button type="button" class="btn-secundario" onclick="abrirModalEditarSancion(${s.id})">Modificar</button>
                    <button type="button" class="btn-peligro" onclick="eliminarSancion(${s.id})">Eliminar</button>` : ""}
                </div>
            </td>
        </tr>`;
    }).join("");
}

function filtrarSanciones(event) {
    event.preventDefault();
    cargarSanciones();
}

function limpiarFiltrosSanciones() {
    document.getElementById("sanc-filtro-usuario").value = "";
    document.getElementById("sanc-filtro-estado").value = "";
    cargarSanciones();
}

/** Abre el modal con el detalle completo de una sanción (CA2). */
function mostrarDetalleSancion(id) {
    const s = sancionesListadas.get(id);
    if (!s) return;
    const badge = s.estado === "Activa"
        ? `<span class="badge-estado badge-activa">Activa</span>`
        : `<span class="badge-estado badge-cumplida">Cumplida</span>`;
    const prestamo = s.prestamo_id
        ? `#${s.prestamo_id}${s.libro_titulo ? ` — ${escaparHtml(s.libro_titulo)}` : ""}${s.codigo_inventario ? ` (${escaparHtml(s.codigo_inventario)})` : ""}`
        : "Sin préstamo asociado";
    document.getElementById("modal-sancion-cuerpo").innerHTML = `
        <dt>Sanción</dt><dd>#${s.id}</dd>
        <dt>Lector</dt><dd>${escaparHtml(s.usuario_nombre)} (C.I. ${escaparHtml(s.usuario_cedula)})</dd>
        <dt>Correo</dt><dd>${escaparHtml(s.usuario_correo)}</dd>
        <dt>Motivo</dt><dd>${escaparHtml(s.motivo)}</dd>
        <dt>Fecha de inicio</dt><dd>${s.fecha_inicio}</dd>
        <dt>Fecha de fin</dt><dd>${s.fecha_fin}</dd>
        <dt>Estado</dt><dd>${badge}</dd>
        <dt>Días restantes</dt><dd>${s.estado === "Activa" ? `${s.dias_restantes} día(s)` : "—"}</dd>
        <dt>Préstamo asociado</dt><dd>${prestamo}</dd>
    `;
    document.getElementById("modal-sancion").showModal();
}

function cerrarDetalleSancion() {
    const modal = document.getElementById("modal-sancion");
    if (modal.open) modal.close();
}

// Cerrar el detalle al hacer clic fuera del diálogo (en el backdrop).
const modalDetalleSancion = document.getElementById("modal-sancion");
modalDetalleSancion.addEventListener("click", event => {
    if (event.target === modalDetalleSancion) cerrarDetalleSancion();
});

// ---------- HU Modificar sanciones / Eliminar sanciones (Sprint 2) ----------
let sancionEnEdicion = null;

function mostrarErrorModalSancion(mensaje) {
    const el = document.getElementById("mod-sanc-error");
    el.style.display = mensaje ? "block" : "none";
    el.innerText = mensaje || "";
}

/** Abre el modal precargado con el motivo y la fecha de fin actuales. */
function abrirModalEditarSancion(id) {
    const s = sancionesListadas.get(id);
    if (!s) return;
    showFeedback(null, null);
    mostrarErrorModalSancion(null);
    sancionEnEdicion = { id: s.id, motivo: s.motivo, fecha_fin: s.fecha_fin, fecha_inicio: s.fecha_inicio };
    document.getElementById("mod-sanc-etiqueta").innerText = `(ID #${s.id})`;
    document.getElementById("mod-sanc-lector").innerText =
        `Lector: ${s.usuario_nombre} (C.I. ${s.usuario_cedula}) · Inicio: ${s.fecha_inicio} · Estado actual: ${s.estado}`;
    document.getElementById("mod-sanc-motivo").value = s.motivo;
    const fin = document.getElementById("mod-sanc-fin");
    fin.value = s.fecha_fin;
    fin.min = s.fecha_inicio;
    document.getElementById("modal-editar-sancion").showModal();
    document.getElementById("mod-sanc-motivo").focus();
}

function cerrarModalEditarSancion() {
    document.getElementById("modal-editar-sancion").close();
}

/**
 * HU Modificar sanciones: envía por PUT solo los campos que cambiaron. En
 * éxito cierra el modal y recarga la tabla; en error muestra el mensaje del
 * backend dentro del propio modal.
 */
async function modificarSancion(event) {
    event.preventDefault();
    mostrarErrorModalSancion(null);
    if (!sancionEnEdicion) return;

    const motivo = document.getElementById("mod-sanc-motivo").value.trim();
    const fechaFin = document.getElementById("mod-sanc-fin").value;
    if (!motivo) return mostrarErrorModalSancion("El motivo de la sanción es obligatorio.");
    if (!fechaFin) return mostrarErrorModalSancion("Indique la fecha de fin.");
    if (fechaFin < sancionEnEdicion.fecha_inicio) {
        return mostrarErrorModalSancion("La fecha de fin no puede ser anterior a la fecha de inicio de la sanción.");
    }

    const payload = {};
    if (motivo !== sancionEnEdicion.motivo) payload.motivo = motivo;
    if (fechaFin !== sancionEnEdicion.fecha_fin) payload.fecha_fin = fechaFin;
    if (!Object.keys(payload).length) return mostrarErrorModalSancion("No hay cambios para guardar.");

    const boton = document.getElementById("mod-sanc-guardar");
    boton.disabled = true;
    try {
        const res = await fetch(`${API_URL}/sanciones/${sancionEnEdicion.id}`, {
            method: "PUT",
            headers: authHeaders(),
            body: JSON.stringify(payload)
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "No se pudo modificar la sanción.");

        cerrarModalEditarSancion();
        showFeedback(`La sanción #${data.id} fue modificada exitosamente (estado: ${data.estado}).`, null);
        await cargarSanciones();
    } catch (err) {
        mostrarErrorModalSancion(err.message);
    } finally {
        boton.disabled = false;
    }
}

const modalEditarSancion = document.getElementById("modal-editar-sancion");
modalEditarSancion.addEventListener("close", () => {
    sancionEnEdicion = null;
    document.getElementById("form-modificar-sancion").reset();
    mostrarErrorModalSancion(null);
});
modalEditarSancion.addEventListener("click", event => {
    if (event.target === modalEditarSancion) cerrarModalEditarSancion();
});

/** HU Eliminar sanciones: pide confirmación y elimina la sanción (DELETE). */
async function eliminarSancion(id) {
    showFeedback(null, null);
    const s = sancionesListadas.get(id);
    const etiqueta = s ? `#${s.id} de ${s.usuario_nombre} (${s.motivo}, ${s.estado})` : `#${id}`;
    if (!window.confirm(`¿Seguro que desea eliminar la sanción ${etiqueta}? Esta acción no se puede deshacer.`)) return;

    try {
        const res = await fetch(`${API_URL}/sanciones/${id}`, {
            method: "DELETE",
            headers: authHeaders()
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "No se pudo eliminar la sanción.");
        showFeedback(data.mensaje || `Sanción #${id} eliminada correctamente.`, null);
        await cargarSanciones();
    } catch (err) {
        showFeedback(null, err.message);
    }
}

async function crearSancion(event) {
    event.preventDefault();
    showFeedback(null, null);
    const pidRaw = document.getElementById("sanc-prestamo").value.trim();
    const payload = {
        usuario_id: parseInt(document.getElementById("sanc-usuario").value, 10),
        prestamo_id: pidRaw ? parseInt(pidRaw, 10) : null,
        motivo: document.getElementById("sanc-motivo").value,
        fecha_fin: document.getElementById("sanc-fin").value
    };
    const res = await fetch(`${API_URL}/sanciones`, {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify(payload)
    });
    const data = await res.json();
    if (!res.ok) return showFeedback(null, data.detail || "Error al registrar sanción");
    showFeedback(data.mensaje, null);
    document.getElementById("sanc-motivo").value = "";
    document.getElementById("sanc-fin").value = "";
    await cargarSanciones();
}
