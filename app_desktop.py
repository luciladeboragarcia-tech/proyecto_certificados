import sqlite3   # Permite conectarse y trabajar con la base de datos SQLite
import tkinter as tk  # Librería estándar de Python para crear interfaces gráficas
from tkinter import ttk, messagebox  # ttk: widgets modernos | messagebox: ventanas de aviso
from PIL import Image, ImageTk  # Pillow: para cargar y mostrar imágenes (el logo)
import os  # Para abrir el PDF generado
import datetime  # Para obtener la fecha actual
from reportlab.lib.pagesizes import A4  # Tamaño de hoja A4 para el PDF
from reportlab.lib.units import mm  # Unidad de medida en milímetros
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle  # Estilos de texto
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image as ImagenPDF  # Elementos del PDF
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT  # Alineaciones de texto
import urllib.parse   # Para "escapar" texto y meterlo en una URL (?text=...)
import webbrowser     # Para abrir el navegador con el enlace armado
import shutil    # Para copiar archivos al restaurar una copia
import glob      # Para listar los archivos de la carpeta copias/


# ============================================================
# CONEXIÓN A LA BASE DE DATOS
# ============================================================
# sqlite3.connect() abre (o crea si no existe) el archivo de la
# base de datos. Sin conexión no se puede guardar ni consultar nada.
conexion = sqlite3.connect("alumnos.db")
cursor = conexion.cursor()  # El cursor es el "lápiz" que ejecuta las instrucciones SQL

# ============================================================
# CREACIÓN DE LA TABLA (si no existe)
# ============================================================
# Crea la tabla "alumnos". IF NOT EXISTS evita que falle si ya existe.
cursor.execute("""
CREATE TABLE IF NOT EXISTS alumnos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,  -- Número único que se genera solo (1, 2, 3...)
    dni TEXT UNIQUE NOT NULL,              -- DNI del alumno: texto, no se repite y es obligatorio
    nombre TEXT NOT NULL,                  -- Nombre: obligatorio
    apellido TEXT NOT NULL,                -- Apellido: obligatorio
    nivel TEXT NOT NULL,                   -- Nivel educativo (siempre "Secundaria")
    curso TEXT,                            -- Curso o año (puede quedar vacío)
    fecha_ingreso TEXT,                    -- Fecha de ingreso en formato AAAA-MM-DD
    fecha_egreso TEXT,                     -- Fecha de egreso en formato AAAA-MM-DD
    estado TEXT NOT NULL                   -- Situación: Cursando, Egreso o Abandono
)
""")
conexion.commit()  # Guarda los cambios de forma permanente

# ============================================================
# CONFIGURACIÓN DE LAS COPIAS DE SEGURIDAD
# ============================================================
CARPETA_COPIAS = "copias"        # Carpeta donde se guardan los respaldos
MAX_COPIAS = 30                  # Cuántas copias se conservan (las más viejas se borran)
INTERVALO_HORAS = 24             # Cada cuántas horas se hace una copia automática
os.makedirs(CARPETA_COPIAS, exist_ok=True)   # Crea la carpeta si no existe

# ============================================================
# FUNCIÓN: DEVOLVER LA RUTA DEL ESCRITORIO DEL USUARIO
# ============================================================
def ruta_escritorio():
    """
    Devuelve la carpeta Escritorio del usuario actual.
    Funciona en Windows, Linux y Mac.
    """
    escritorio = os.path.join(os.path.expanduser("~"), "Desktop")  # Arma la ruta "carpeta del usuario + Desktop"

    # En Windows con OneDrive el Escritorio suele estar redirigido,
    # así que se consulta la ruta real registrada en el sistema.
    if os.name == "nt":   # "nt" significa que estamos en Windows
        try:
            import winreg   # Módulo de Windows para leer el registro del sistema
            clave = winreg.OpenKey(   # Abre la clave del registro donde Windows guarda las carpetas del usuario
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders")
            valor, _ = winreg.QueryValueEx(clave, "Desktop")   # Lee el valor de la carpeta "Desktop"
            winreg.CloseKey(clave)   # Cierra la clave del registro
            escritorio = os.path.expandvars(valor)   # Resuelve %USERPROFILE% si aparece
        except Exception:
            pass   # Si falla, se queda con la ruta genérica de arriba

    # Si por algún motivo no existe, se usa la carpeta del programa
    if not os.path.isdir(escritorio):   # isdir() dice si la carpeta realmente existe
        return os.getcwd()              # getcwd() devuelve la carpeta donde está el programa
    return escritorio                   # Devuelve la ruta del Escritorio

# ============================================================
# FUNCIÓN: GENERAR E IMPRIMIR CONSTANCIA
# ============================================================
def generar_constancia(fila, tipo_constancia):
    """
    Genera un PDF con la constancia del alumno en formato oficial
    y lo abre para imprimir.
    fila: tupla con los datos del alumno (id, dni, nombre, apellido,
          nivel, curso, fecha_ingreso, fecha_egreso, estado)
    tipo_constancia: "pase", "regular" o "vacante"
    """
    # Desempaqueta la fila: cada variable recibe un dato de la base, en el mismo orden
    id, dni, nombre, apellido, nivel, curso, fecha_ingreso, fecha_egreso, estado = fila
    nombre_completo = f"{apellido}, {nombre}"  # Orden oficial: Apellido, Nombre

    # Título y cuerpo según el tipo de constancia
    if tipo_constancia == "pase":   # Si se eligió "pase"
        titulo = "CONSTANCIA DE PASE EN TRÁMITE"
        cuerpo = (   # Texto con marcas {nombre}, {dni}, etc. que se completan más abajo
            "Por la presente se hace constar que: <b>{nombre}</b> – "
            "<b>DNI N° {dni}</b> ha cursado el <b>{curso}</b> del secundario "
            "en la EPET N° 28 en la Tecnicatura en Mecanización Agropecuaria, "
            "hasta el {fecha_egreso}.<br/><br/>"
            "Se deja constancia de que el pase definitivo se encuentra en trámite."
        )
        pie = "Pje. Gentil, San Pedro, {fecha_texto}."
    elif tipo_constancia == "regular":   # Si se eligió "regular"
        titulo = "CONSTANCIA DE ALUMNO REGULAR"
        cuerpo = (
            "Por la presente se deja constancia que: <b>{nombre}</b> – "
            "<b>DNI N° {dni}</b> es alumno/a regular del <b>{curso}</b>, "
            "en ésta Institución Educativa.<br/><br/>"
            "Se expide la presente a pedido de la interesada, para ser "
            "presentada ante las autoridades que la requieran."
        )
        pie = "Pje. Gentil, San Pedro, Misiones; {fecha_texto}.-"
    else:  # vacante   (cualquier otro caso = vacante)
        titulo = "CONSTANCIA DE VACANTE"
        cuerpo = (
            "La EPET Nº 28 de Paraje Gentil, San Pedro, informa que la "
            "institución cuenta con vacante para la inscripción de la "
            "alumna, <b>{nombre}</b> – <b>DNI N° {dni}</b> en "
            "<b>{curso}</b> secundaria técnica, orientación Mecanización "
            "Agropecuaria, ciclo lectivo {anio_actual}.<br/><br/>"
            "Se extiende la presente a pedido de la interesada."
        )
        pie = "Pje. Gentil, San Pedro, {fecha_texto}.-"

    # Si el alumno ya egresó o abandonó, no se puede hacer una constancia de bacante,
        if estado in ["Egreso", "Abandono"] and tipo_constancia == "vacante":
            messagebox.showwarning("Aviso", "El alumno no está cursando actualmente. No se puede generar constancia.", parent=ventana)
            return   # Corta la función acá, no genera el PDF

    dni_formateado = f"{int(dni):,}".replace(",", ".")  # Formatea el DNI con puntos (ej: 38.123.456)
    hoy = datetime.date.today()   # Fecha de hoy
    meses = ["enero", "febrero", "marzo", "abril", "mayo", "junio",   # Lista de meses en texto
             "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
    # Arma la frase de la fecha: "a los 7 días del mes de diciembre del 2026"
    # hoy.month - 1 porque las listas empiezan en 0 (enero = posición 0)
    fecha_texto = f"a los {hoy.day} días del mes de {meses[hoy.month - 1]} del {hoy.year}"

    # Completa las marcas del cuerpo con los datos reales del alumno
    texto_cuerpo = cuerpo.format(
        nombre=nombre_completo, dni=dni_formateado,
        curso=curso if curso else "—",                                    # Si no hay curso, muestra un guion
        fecha_egreso=fecha_egreso if fecha_egreso else "la fecha",        # Si no hay fecha, dice "la fecha"
        anio_actual=hoy.year
    )
    texto_pie = pie.format(fecha_texto=fecha_texto)   # Completa la fecha del pie

    # Se arma la ruta completa dentro del Escritorio
    nombre_archivo = os.path.join(ruta_escritorio(), f"Constancia_{apellido}_{nombre}.pdf")

    # Crea el documento PDF A4 con márgenes de 30 mm en los cuatro lados
    doc = SimpleDocTemplate(nombre_archivo, pagesize=A4,
                            leftMargin=30*mm, rightMargin=30*mm,
                            topMargin=30*mm, bottomMargin=30*mm)

    estilos = getSampleStyleSheet()   # Trae los estilos de texto que ya vienen con ReportLab
    # Estilo del encabezado: alineado a la izquierda, tamaño 11
    estilo_encabezado = ParagraphStyle(
        "Encabezado", parent=estilos["BodyText"],
        alignment=TA_LEFT, fontSize=11, leading=14, spaceAfter=2)
    # Estilo del título: centrado, grande y en negrita
    estilo_titulo = ParagraphStyle(
        "TituloCentrado", parent=estilos["Title"],
        alignment=TA_CENTER, fontSize=16, bold=True, spaceBefore=20, spaceAfter=20)
    # Estilo del cuerpo: justificado (parejo de los dos lados), tamaño 12
    estilo_cuerpo = ParagraphStyle(
        "CuerpoJustificado", parent=estilos["BodyText"],
        alignment=TA_JUSTIFY, fontSize=12, leading=18)
    # Estilo de la línea de fecha: con espacio arriba para separarla
    estilo_fecha = ParagraphStyle(
        "Fecha", parent=estilos["BodyText"],
        alignment=TA_JUSTIFY, fontSize=12, leading=18, spaceBefore=20)
    # Estilo de la firma: centrada y con mucho espacio arriba para que quede abajo
    estilo_firma = ParagraphStyle(
        "Firma", parent=estilos["BodyText"],
        alignment=TA_CENTER, fontSize=12, spaceBefore=80)

    # Carga las imágenes (escudo, fundación y firma). Si alguna falta, queda en None
    escudo = None
    fundacion = None
    firma = None
    try:
        escudo = ImagenPDF("imagen/escudo.jpg", width=10*mm, height=10*mm, hAlign="LEFT")   # Escudo chico, a la izquierda
    except Exception:
        escudo = None   # Si el archivo no existe o está dañado, no se usa
    try:
        fundacion = ImagenPDF("imagen/fundacion.jpg", width=60*mm, height=25*mm, hAlign="RIGHT")   # Logo de la fundación, a la derecha
    except Exception:
        fundacion = None
    try:
        firma = ImagenPDF("imagen/firma.jpg", width=60*mm, height=30*mm, hAlign="CENTER")   # Imagen de la firma, centrada
    except Exception:
        firma = None

    contenido = []   # Lista donde se van agregando los elementos del PDF, en orden
    if escudo is not None:
        contenido.append(escudo)          # Escudo arriba
        contenido.append(Spacer(1, 10))   # Espacio en blanco de 10 puntos
    if fundacion is not None:
        contenido.append(fundacion)       # Fundación debajo del escudo
        contenido.append(Spacer(1, 10))
    # Encabezado oficial de la escuela, línea por línea
    contenido.append(Paragraph("Provincia de Misiones.", estilo_encabezado))
    contenido.append(Paragraph("Consejo General de Educación.", estilo_encabezado))
    contenido.append(Paragraph("Dirección de Educación Técnica.", estilo_encabezado))
    contenido.append(Paragraph("EPET Nº 28 – Esc. Lucas Giovanni Fossati N°382 – 2° Categoría – Zona “C”.", estilo_encabezado))
    contenido.append(Spacer(1, 20))   # Espacio antes del título
    contenido.append(Paragraph(titulo, estilo_titulo))   # Título de la constancia
    contenido.append(Spacer(1, 20))
    contenido.append(Paragraph(texto_cuerpo, estilo_cuerpo))   # Texto principal
    contenido.append(Spacer(1, 20))
    contenido.append(Paragraph(texto_pie, estilo_fecha))   # Lugar y fecha

    if firma is not None:
        contenido.append(Spacer(1, 10))
        contenido.append(firma)           # Firma y sello al final
    doc.build(contenido)   # Arma el PDF con todos los elementos de la lista
    os.startfile(nombre_archivo)  # Abre el PDF para imprimir (solo funciona en Windows)
    messagebox.showinfo("Constancia", "Constancia generada correctamente. Revise el PDF para imprimir.")

# ============================================================
# VENTANA: ELEGIR TIPO DE CONSTANCIA
# ============================================================
def elegir_constancia(fila):
    """Abre una ventana con las 3 opciones de constancia para el alumno buscado."""
    ventana_constancia = tk.Toplevel(ventana)   # Crea una ventana secundaria sobre la principal
    ventana_constancia.title("Elegir tipo de constancia")
    ventana_constancia.geometry("400x300")        # Ancho x alto
    ventana_constancia.configure(bg="#f7f7f7")    # Fondo gris claro

    tk.Label(ventana_constancia, text="Seleccione el tipo de constancia:",
             bg="#f7f7f7", font=("Arial", 12)).pack(pady=20)   # Texto de indicación

    # Cada botón llama a generar_constancia con la fila del alumno y el tipo elegido
    # lambda se usa para poder pasar argumentos al hacer clic
    ttk.Button(ventana_constancia, text="📄 Constancia de Pase",
               command=lambda: generar_constancia(fila, "pase")).pack(pady=8, ipadx=20, ipady=5)
    ttk.Button(ventana_constancia, text="📄 Constancia de Alumno Regular",
               command=lambda: generar_constancia(fila, "regular")).pack(pady=8, ipadx=20, ipady=5)
    ttk.Button(ventana_constancia, text="📄 Constancia de Vacante",
               command=lambda: generar_constancia(fila, "vacante")).pack(pady=8, ipadx=20, ipady=5)
    ttk.Button(ventana_constancia, text="Cerrar",
               command=ventana_constancia.destroy).pack(pady=15)   # destroy() cierra la ventana

# ============================================================
# FUNCIÓN: ARMAR EL TEXTO DEL MENSAJE
# ============================================================
def armar_mensaje(fila):
    """Devuelve un texto listo para enviar por WhatsApp o Gmail."""
    id, dni, nombre, apellido, nivel, curso, fecha_ingreso, fecha_egreso, estado = fila
    # Se arma línea por línea para que se lea bien en el celular
    lineas = [
        "EPET N° 28 - Esc. Lucas Giovanni Fossati N°382",
        f"Alumno/a: {apellido}, {nombre}",
        f"DNI: {dni}",
        f"Nivel: {nivel}",
        f"Curso: {curso if curso else '—'}",
        f"Estado: {estado}",
        f"Fecha de ingreso: {fecha_ingreso if fecha_ingreso else '—'}",
        f"Fecha de egreso: {fecha_egreso if fecha_egreso else '—'}",
    ]
    return "\n".join(lineas)   # Une todas las líneas con un salto de línea


# ============================================================
# FUNCIÓN: ENVIAR POR WHATSAPP
# ============================================================
def enviar_whatsapp(fila):
    """Abre WhatsApp con el mensaje precargado. El usuario elige el contacto."""
    # quote() convierte espacios, tildes y saltos de línea a formato válido de URL
    texto_url = urllib.parse.quote(armar_mensaje(fila))
    # Sin número, wa.me pide elegir el contacto dentro de WhatsApp
    webbrowser.open(f"https://wa.me/?text={texto_url}")


# ============================================================
# FUNCIÓN: ENVIAR POR GMAIL
# ============================================================
def enviar_gmail(fila):
    """Abre la ventana de redacción de Gmail con asunto y cuerpo ya cargados."""
    id, dni, nombre, apellido, nivel, curso, fecha_ingreso, fecha_egreso, estado = fila
    asunto = f"Datos del alumno {apellido}, {nombre} - DNI {dni}"   # Asunto del correo
    cuerpo = armar_mensaje(fila)                                    # Mismo texto que WhatsApp
    # view=cm abre el compositor; fs=1 = pantalla completa
    enlace = (
        "https://mail.google.com/mail/?view=cm&fs=1"
        f"&su={urllib.parse.quote(asunto)}"     # su = asunto (subject)
        f"&body={urllib.parse.quote(cuerpo)}"   # body = cuerpo del mensaje
    )
    webbrowser.open(enlace)   # Abre el navegador con ese enlace

# ============================================================
# FUNCIÓN: HACER UNA COPIA DE SEGURIDAD
# ============================================================
def hacer_copia(avisar=False):
    """
    Copia alumnos.db dentro de la carpeta copias/ con fecha y hora.
    avisar=True muestra un mensaje al terminar (para el botón manual).
    """
    try:
        # Nombre del archivo: alumnos_2026-11-29_16-06-12.db
        marca_tiempo = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")   # Fecha y hora actual formateada
        destino = os.path.join(CARPETA_COPIAS, f"alumnos_{marca_tiempo}.db")   # Ruta completa del respaldo

        # sqlite3.connect(destino) crea el archivo de destino y backup()
        # copia la base completa de forma segura, aunque esté en uso.
        destino_conexion = sqlite3.connect(destino)   # Abre (crea) el archivo de la copia
        conexion.backup(destino_conexion)   # Vuelca el contenido de la base actual
        destino_conexion.close()            # Cierra la conexión de la copia

        # --- Limpieza: borrar las copias más viejas si se pasa del máximo ---
        copias = sorted(glob.glob(os.path.join(CARPETA_COPIAS, "alumnos_*.db")))   # Lista ordenada de todas las copias
        while len(copias) > MAX_COPIAS:     # Mientras haya más copias que el máximo permitido
            os.remove(copias.pop(0))        # pop(0) saca la más antigua (están ordenadas)

        if avisar:   # Solo si se pidió avisar (botón manual)
            messagebox.showinfo("Copia de seguridad",
                                f"Copia creada correctamente:\n{destino}")
        return destino   # Devuelve la ruta de la copia creada
    except Exception as e:   # Si algo falla, muestra el error
        messagebox.showerror("Error", f"No se pudo crear la copia de seguridad:\n{e}")
        return None


# ============================================================
# FUNCIÓN: COPIAR AUTOMÁTICAMENTE AL INICIAR
# ============================================================
def copia_automatica():
    """
    Hace una copia solo si pasaron INTERVALO_HORAS desde la última.
    Se llama una vez al abrir el programa.
    """
    copias = sorted(glob.glob(os.path.join(CARPETA_COPIAS, "alumnos_*.db")))   # Todas las copias, ordenadas
    if not copias:             # Si la lista está vacía (no hay ninguna copia)
        hacer_copia()          # Primera vez: no hay ninguna copia todavía
        return

    ultima = copias[-1]        # La más reciente (último elemento de la lista)
    fecha_ultima = datetime.datetime.fromtimestamp(os.path.getmtime(ultima))   # Fecha de modificación del archivo
    horas_pasadas = (datetime.datetime.now() - fecha_ultima).total_seconds() / 3600   # Diferencia en horas (3600 seg = 1 hora)

    if horas_pasadas >= INTERVALO_HORAS:   # Si ya pasó el tiempo configurado
        hacer_copia()          # Ya pasó el tiempo: se hace otra


# ============================================================
# FUNCIÓN: RESTAURAR UNA COPIA
# ============================================================
def restaurar_copia():
    """
    Muestra las copias disponibles, deja elegir una y reemplaza
    la base actual. Después hay que reiniciar el programa.
    """
    # reverse=True ordena de la más nueva a la más vieja
    copias = sorted(glob.glob(os.path.join(CARPETA_COPIAS, "alumnos_*.db")), reverse=True)
    if not copias:   # Si no hay copias, avisa y sale
        messagebox.showwarning("Restaurar", "No hay copias de seguridad guardadas.")
        return

    # Ventana con la lista de copias (la más reciente primero)
    ventana_restaurar = tk.Toplevel(ventana)
    ventana_restaurar.title("Restaurar copia de seguridad")
    ventana_restaurar.geometry("450x350")
    ventana_restaurar.configure(bg="#f7f7f7")

    tk.Label(ventana_restaurar, text="Seleccione la copia a restaurar:",
             bg="#f7f7f7", font=("Arial", 11)).pack(pady=10)

    lista = tk.Listbox(ventana_restaurar, width=50, height=10, font=("Arial", 10))   # Caja con la lista de archivos
    lista.pack(padx=20, pady=10)
    for copia in copias:
        # Se muestra solo el nombre del archivo, no la ruta completa
        lista.insert("end", os.path.basename(copia))   # "end" = agregar al final de la lista

    def confirmar_restauracion():
        seleccion = lista.curselection()   # Índice elegido (tupla vacía si no eligió)
        if not seleccion:                  # Si no eligió nada
            messagebox.showwarning("Aviso", "Seleccione una copia de la lista.",
                                   parent=ventana_restaurar)
            return
        archivo = copias[seleccion[0]]     # Ruta completa del archivo elegido

        # Confirmación: restaurar pisa los datos actuales
        if not messagebox.askyesno(        # askyesno devuelve True si elige "Sí"
                "Confirmar",
                "Se reemplazarán los datos actuales por los de la copia.\n"
                "¿Desea continuar?",
                parent=ventana_restaurar):
            return   # Si dice que no, no hace nada

        try:
            # Antes de restaurar se guarda una copia del estado actual,
            # así no se pierde nada si la restauración fue un error.
            hacer_copia()

            cursor.close()          # Se cierran la base y el cursor actuales
            conexion.close()
            shutil.copy2(archivo, "alumnos.db")   # Se reemplaza el archivo (copy2 también copia la fecha)

            messagebox.showinfo("Restaurar",
                                "Copia restaurada. Cierre y vuelva a abrir el programa.",
                                parent=ventana_restaurar)
            ventana_restaurar.destroy()   # Cierra la ventana de restaurar
            ventana.quit()          # Cierra la app para que se recargue la base
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo restaurar:\n{e}",
                                 parent=ventana_restaurar)

    ttk.Button(ventana_restaurar, text="Restaurar esta copia",
               command=confirmar_restauracion).pack(pady=5, ipadx=20, ipady=5)
    ttk.Button(ventana_restaurar, text="Cerrar",
               command=ventana_restaurar.destroy).pack(pady=5)

# ============================================================
# VENTANA: BUSCAR ALUMNO POR DNI
# ============================================================
def abrir_buscar():
    ventana_buscar = tk.Toplevel(ventana)   # Ventana secundaria
    ventana_buscar.title("Buscar alumno por DNI")
    ventana_buscar.geometry("500x650")   # Un poco más alta para que entren los botones
    ventana_buscar.configure(bg="#f7f7f7")

    tk.Label(ventana_buscar, text="Ingrese el DNI a buscar:",
             bg="#f7f7f7", font=("Arial", 11)).pack(pady=15)
    entrada_dni = tk.Entry(ventana_buscar, width=25, font=("Arial", 12))   # Caja para escribir el DNI
    entrada_dni.pack()

    marco_ficha = tk.Frame(ventana_buscar, bg="#ffffff", relief="groove", bd=2)   # Recuadro blanco donde se muestra la ficha
    marco_ficha.pack(pady=20, padx=20, fill="both", expand=True)   # fill+expand: ocupa el espacio disponible

    def realizar_busqueda():
        for widget in marco_ficha.winfo_children():   # Recorre todo lo que hay dentro del recuadro
            widget.destroy()                          # y lo borra, para no superponer búsquedas

        dni = entrada_dni.get().strip()   # Lee el DNI escrito y quita espacios sobrantes
        if not dni:                       # Si está vacío
            messagebox.showwarning("Aviso", "Ingrese un DNI.", parent=ventana_buscar)
            return
        if not dni.isdigit():             # Si tiene letras u otros caracteres
            messagebox.showwarning("Aviso", "El DNI debe ser numérico.", parent=ventana_buscar)
            return
        # Consulta la base. El "?" se reemplaza por el valor de dni (evita inyección SQL)
        cursor.execute("SELECT * FROM alumnos WHERE dni = ?", (dni,))
        fila = cursor.fetchone()   # Trae una sola fila (o None si no hay resultado)

        if fila is None:   # No existe ese DNI
            tk.Label(marco_ficha, text="No se encontró ningún alumno con ese DNI.",
                     bg="#ffffff", fg="red").pack(pady=20)
            # Si no hay alumno, se borra la fila guardada de una búsqueda anterior
            if hasattr(ventana_buscar, "fila_actual"):   # hasattr pregunta si existe ese atributo
                del ventana_buscar.fila_actual           # del lo elimina
            return

        # Desempaqueta la fila encontrada
        id, dni, nombre, apellido, nivel, curso, fecha_ingreso, fecha_egreso, estado = fila

        datos = [   # Lista de pares (etiqueta, valor) que se van a mostrar
            ("DNI:", dni),
            ("Nombre:", f"{nombre} {apellido}"),
            ("Nivel:", nivel),
            ("Curso:", curso if curso else "—"),
            ("Fecha de ingreso:", fecha_ingreso if fecha_ingreso else "—"),
            ("Fecha de egreso:", fecha_egreso if fecha_egreso else "—"),
            ("Estado:", estado),
        ]
        for etiqueta, valor in datos:   # Recorre cada par
            fila_texto = tk.Frame(marco_ficha, bg="#ffffff")   # Una línea de la ficha
            fila_texto.pack(fill="x", padx=10, pady=2)
            tk.Label(fila_texto, text=etiqueta, bg="#ffffff",
                     font=("Arial", 10, "bold"), width=17, anchor="w").pack(side="left")   # Etiqueta en negrita a la izquierda
            tk.Label(fila_texto, text=valor, bg="#ffffff",
                     font=("Arial", 10), anchor="w").pack(side="left")                     # Valor al lado

        ventana_buscar.fila_actual = fila   # Guarda la fila en la ventana para usarla en los botones

    # --- Función interna para evitar repetir el "if hasattr" en cada botón ---
    def con_alumno(accion):
        """Ejecuta accion(fila) solo si ya se buscó un alumno."""
        if hasattr(ventana_buscar, "fila_actual"):   # Si ya hay un alumno buscado
            accion(ventana_buscar.fila_actual)       # Ejecuta la acción pasándole la fila
        else:                                        # Si no
            messagebox.showwarning("Aviso", "Primero busque un alumno por DNI.",
                                   parent=ventana_buscar)

    ttk.Button(ventana_buscar, text="Buscar", command=realizar_busqueda).pack(pady=5)
    ttk.Button(ventana_buscar, text="🖨️  Imprimir constancia",
               command=lambda: con_alumno(elegir_constancia)).pack(pady=5)
    # Botón nuevo: WhatsApp
    ttk.Button(ventana_buscar, text="💬  Enviar por WhatsApp",
               command=lambda: con_alumno(enviar_whatsapp)).pack(pady=5)
    # Botón nuevo: Gmail
    ttk.Button(ventana_buscar, text="✉️  Enviar por Gmail",
               command=lambda: con_alumno(enviar_gmail)).pack(pady=5)
    ttk.Button(ventana_buscar, text="Cerrar", command=ventana_buscar.destroy).pack(pady=5)


# ============================================================
# VENTANA: REGISTRAR NUEVO ALUMNO
# ============================================================
def abrir_registrar():
    ventana_registrar = tk.Toplevel(ventana)
    ventana_registrar.title("Registrar nuevo alumno")
    ventana_registrar.geometry("500x500")
    ventana_registrar.configure(bg="#f7f7f7")

    marco_texto = tk.Frame(ventana_registrar, bg="#f7f7f7")   # Contenedor de los campos
    marco_texto.pack(pady=10)

    campos_texto = ["DNI", "Nombre", "Apellido",
                    "Fecha de ingreso (DD/MM/AAAA)", "Fecha de egreso (DD/MM/AAAA)"]
    entradas = {}   # Diccionario: guarda cada caja de texto con el nombre de su campo
    for campo in campos_texto:   # Recorre la lista de campos
        fila = tk.Frame(marco_texto, bg="#f7f7f7")   # Una línea por campo
        fila.pack(fill="x", padx=30, pady=4)         # Se acomoda a lo ancho, con margen
        tk.Label(fila, text=campo + ":", bg="#f7f7f7",
                 font=("Arial", 10), width=28, anchor="w").pack(side="left")   # Etiqueta del campo a la izquierda
        entrada = tk.Entry(fila, width=18, font=("Arial", 10))   # Caja de texto para escribir
        entrada.pack(side="left")                                # Al lado de la etiqueta
        entradas[campo] = entrada   # Se guarda la caja en el diccionario con su nombre

    # Nivel: texto fijo
    fila_nivel = tk.Frame(marco_texto, bg="#f7f7f7")
    fila_nivel.pack(fill="x", padx=30, pady=4)
    tk.Label(fila_nivel, text="Nivel:", bg="#f7f7f7",
             font=("Arial", 10), width=28, anchor="w").pack(side="left")
    tk.Label(fila_nivel, text="Secundaria", bg="#f7f7f7",
             font=("Arial", 10), width=18, anchor="w").pack(side="left")   # No es editable: siempre "Secundaria"

    # Curso: menú desplegable
    fila_curso = tk.Frame(marco_texto, bg="#f7f7f7")
    fila_curso.pack(fill="x", padx=30, pady=4)
    tk.Label(fila_curso, text="Curso:", bg="#f7f7f7",
             font=("Arial", 10), width=28, anchor="w").pack(side="left")
    curso_var = tk.StringVar(value="1 año")   # Variable que guarda el curso elegido (empieza en "1 año")
    ttk.Combobox(fila_curso, textvariable=curso_var, state="readonly",   # readonly: solo se puede elegir de la lista
                 values=["1 año", "2 año", "3 año", "4 año", "5 año", "6 año"],
                 width=17).pack(side="left")

    # Estado: menú desplegable
    fila_estado = tk.Frame(marco_texto, bg="#f7f7f7")
    fila_estado.pack(fill="x", padx=30, pady=4)
    tk.Label(fila_estado, text="Estado:", bg="#f7f7f7",
             font=("Arial", 10), width=28, anchor="w").pack(side="left")
    estado_var = tk.StringVar(value="Cursando")   # Variable que guarda el estado elegido
    ttk.Combobox(fila_estado, textvariable=estado_var, state="readonly",
                 values=["Cursando", "Egreso", "Abandono"],
                 width=17).pack(side="left")

    def convertir_fecha(texto):
        """Convierte DD/MM/AAAA a AAAA-MM-DD para guardar, o None si está vacío."""
        texto = texto.strip()   # Quita espacios de los costados
        if not texto:           # Si está vacío
            return None         # Devuelve None (se guarda como vacío en la base)
        partes = texto.split("/")   # Corta el texto por las barras: ["07", "12", "2026"]
        if len(partes) != 3:        # Si no tiene exactamente 3 partes, el formato está mal
            return None
        dia, mes, anio = partes     # Asigna cada parte a su variable
        if len(dia) == 2 and len(mes) == 2 and len(anio) == 4:   # Verifica que cada parte tenga el largo correcto
            return f"{anio}-{mes}-{dia}"   # Devuelve el formato que usa SQLite
        return None   # Si no cumple el formato, devuelve None

    def guardar():
        # Lee cada caja de texto y quita espacios sobrantes
        dni = entradas["DNI"].get().strip()
        nombre = entradas["Nombre"].get().strip()
        apellido = entradas["Apellido"].get().strip()
        curso = curso_var.get()   # Curso elegido en el desplegable
        # Convierte las fechas escritas al formato de la base
        fecha_ingreso = convertir_fecha(entradas["Fecha de ingreso (DD/MM/AAAA)"].get())
        fecha_egreso = convertir_fecha(entradas["Fecha de egreso (DD/MM/AAAA)"].get())
        nivel = "Secundaria"  # Nivel fijo
        estado = estado_var.get()   # Estado elegido en el desplegable

        if not dni or not nombre or not apellido:  # Valida obligatorios
            messagebox.showwarning("Aviso", "DNI, Nombre y Apellido son obligatorios.",
                                   parent=ventana_registrar)
            return
        if not dni.isdigit():   # El DNI tiene que ser solo números
            messagebox.showwarning("Aviso", "El DNI debe ser numérico.", parent=ventana_registrar)
            return
        # Busca si ya hay un alumno con ese DNI
        cursor.execute("SELECT * FROM alumnos WHERE dni = ?", (dni,))
        if cursor.fetchone() is not None:  # DNI duplicado
            messagebox.showerror("Error", "Ya existe un alumno con ese DNI.", parent=ventana_registrar)
            return
        # Si el estado es Egreso o Abandono, la fecha de egreso es obligatoria
        if estado in ["Egreso", "Abandono"] and not fecha_egreso:
            messagebox.showwarning("Aviso", "La fecha de egreso es obligatoria para alumnos en estado 'Egreso' o 'Abandono'.", parent=ventana_registrar)
            return
        try:
            # INSERT agrega una fila nueva. Los "?" se completan con los valores de la tupla
            cursor.execute("""
                INSERT INTO alumnos (dni, nombre, apellido, nivel, curso,
                                     fecha_ingreso, fecha_egreso, estado)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (dni, nombre, apellido, nivel, curso, fecha_ingreso, fecha_egreso, estado))
            conexion.commit()   # Confirma y guarda el cambio en el archivo .db
            messagebox.showinfo("Éxito", "Alumno registrado correctamente.", parent=ventana_registrar)
            ventana_registrar.destroy()   # Cierra la ventana de registro
        except sqlite3.IntegrityError:   # Error de la base si se viola una regla (por ejemplo, DNI repetido)
            messagebox.showerror("Error", "Ya existe un alumno con ese DNI.", parent=ventana_registrar)
            return

    ttk.Button(ventana_registrar, text="Guardar", command=guardar).pack(pady=10)
    ttk.Button(ventana_registrar, text="Cerrar", command=ventana_registrar.destroy).pack(pady=5)

# ============================================================
# VENTANA: MODIFICAR ALUMNO
# ============================================================
def abrir_modificar():
    ventana_modificar = tk.Toplevel(ventana)
    ventana_modificar.title("Modificar alumno")
    ventana_modificar.geometry("500x500")
    ventana_modificar.configure(bg="#f7f7f7")

    tk.Label(ventana_modificar, text="Ingrese el DNI del alumno a modificar:",
             bg="#f7f7f7", font=("Arial", 11)).pack(pady=15)
    entrada_dni = tk.Entry(ventana_modificar, width=25, font=("Arial", 12))   # Caja para escribir el DNI a buscar
    entrada_dni.pack()

    campos_texto = ["Nombre", "Apellido",
                    "Fecha de ingreso (DD/MM/AAAA)", "Fecha de egreso (DD/MM/AAAA)"]
    entradas = {}   # Diccionario con las cajas de texto de los campos editables
    marco_formulario = tk.Frame(ventana_modificar, bg="#f7f7f7")   # Contenedor del formulario
    marco_formulario.pack(pady=10)

    nivel_var = tk.StringVar()    # Variable para el nivel (no se usa para editar, es fijo)
    curso_var = tk.StringVar()    # Variable del curso elegido
    estado_var = tk.StringVar()   # Variable del estado elegido

    def convertir_fecha_bd(texto):
        """Convierte AAAA-MM-DD (de la base) a DD/MM/AAAA para mostrar."""
        if not texto:            # Si la fecha está vacía
            return ""            # Devuelve texto vacío
        partes = texto.split("-")   # Corta por los guiones: ["2026", "12", "07"]
        if len(partes) == 3:
            return f"{partes[2]}/{partes[1]}/{partes[0]}"   # Reordena a día/mes/año
        return texto   # Si no tiene el formato esperado, lo devuelve tal cual

    def cargar_datos():
        for widget in marco_formulario.winfo_children():   # Borra lo que haya en el formulario
            widget.destroy()
        entradas.clear()   # Vacía el diccionario de cajas

        dni = entrada_dni.get().strip()   # Lee el DNI escrito
        if not dni:
            messagebox.showwarning("Aviso", "Ingrese un DNI.", parent=ventana_modificar)
            return
        if not dni.isdigit():
            messagebox.showwarning("Aviso", "El DNI debe ser numérico.", parent=ventana_modificar)
            return
        # Busca al alumno en la base
        cursor.execute("SELECT * FROM alumnos WHERE dni = ?", (dni,))
        fila = cursor.fetchone()

        if fila is None:   # No existe ese DNI
            messagebox.showerror("Error", "No se encontró ningún alumno con ese DNI.",
                                 parent=ventana_modificar)
            return

        ventana_modificar.fila_actual = fila  # Guarda la fila para guardar después

        # fila[2]=nombre, fila[3]=apellido, fila[6]=fecha_ingreso, fila[7]=fecha_egreso
        valores_actuales = [fila[2], fila[3],
                            convertir_fecha_bd(fila[6]), convertir_fecha_bd(fila[7])]

        for i, campo in enumerate(campos_texto):   # enumerate da posición (i) y nombre del campo
            fila_campo = tk.Frame(marco_formulario, bg="#f7f7f7")
            fila_campo.pack(fill="x", padx=20, pady=3)
            tk.Label(fila_campo, text=campo + ":", bg="#f7f7f7",
                     font=("Arial", 10), width=28, anchor="w").pack(side="left")
            entrada = tk.Entry(fila_campo, width=18, font=("Arial", 10))
            entrada.insert(0, valores_actuales[i] if valores_actuales[i] else "")   # Carga el dato actual en la caja
            entrada.pack(side="left")
            entradas[campo] = entrada   # Guarda la caja en el diccionario

        # Nivel: texto fijo
        fila_nivel = tk.Frame(marco_formulario, bg="#f7f7f7")
        fila_nivel.pack(fill="x", padx=20, pady=3)
        tk.Label(fila_nivel, text="Nivel:", bg="#f7f7f7",
                 font=("Arial", 10), width=28, anchor="w").pack(side="left")
        tk.Label(fila_nivel, text="Secundaria", bg="#f7f7f7",
                 font=("Arial", 10), width=18, anchor="w").pack(side="left")

        # Curso: menú desplegable
        fila_curso = tk.Frame(marco_formulario, bg="#f7f7f7")
        fila_curso.pack(fill="x", padx=20, pady=3)
        tk.Label(fila_curso, text="Curso:", bg="#f7f7f7",
                 font=("Arial", 10), width=28, anchor="w").pack(side="left")
        curso_var.set(fila[5] if fila[5] else "1 año")   # Muestra el curso guardado (o "1 año" si está vacío)
        ttk.Combobox(fila_curso, textvariable=curso_var, state="readonly",
                     values=["1 año", "2 año", "3 año", "4 año", "5 año", "6 año"],
                     width=17).pack(side="left")

        # Estado: menú desplegable
        fila_estado = tk.Frame(marco_formulario, bg="#f7f7f7")
        fila_estado.pack(fill="x", padx=20, pady=3)
        tk.Label(fila_estado, text="Estado:", bg="#f7f7f7",
                 font=("Arial", 10), width=28, anchor="w").pack(side="left")
        estado_var.set(fila[8])   # Muestra el estado guardado
        ttk.Combobox(fila_estado, textvariable=estado_var, state="readonly",
                     values=["Cursando", "Egreso", "Abandono"],
                     width=17).pack(side="left")

    def convertir_fecha(texto):
        """Convierte DD/MM/AAAA a AAAA-MM-DD para guardar."""
        texto = texto.strip()
        if not texto:
            return None
        partes = texto.split("/")
        if len(partes) != 3:
            return None
        dia, mes, anio = partes
        if len(dia) == 2 and len(mes) == 2 and len(anio) == 4:
            return f"{anio}-{mes}-{dia}"
        return None

    def guardar_cambios():
        # Primero verifica que se haya cargado un alumno antes
        if not hasattr(ventana_modificar, "fila_actual"):
            messagebox.showwarning("Aviso", "Primero cargue el alumno con su DNI.", parent=ventana_modificar)
            return
        # Lee los valores actuales de las cajas y desplegables
        dni = entrada_dni.get().strip()
        nombre = entradas["Nombre"].get().strip()
        apellido = entradas["Apellido"].get().strip()
        curso = curso_var.get()
        fecha_ingreso = convertir_fecha(entradas["Fecha de ingreso (DD/MM/AAAA)"].get())
        fecha_egreso = convertir_fecha(entradas["Fecha de egreso (DD/MM/AAAA)"].get())
        nivel = "Secundaria"  # Nivel fijo
        estado = estado_var.get()

        if not nombre or not apellido:   # Nombre y apellido son obligatorios
            messagebox.showwarning("Aviso", "Nombre y Apellido son obligatorios.", parent=ventana_modificar)
            return
        if not dni.isdigit():            # El DNI debe ser numérico
            messagebox.showwarning("Aviso", "El DNI debe ser numérico.", parent=ventana_modificar)
            return
        if estado in ["Egreso", "Abandono"] and not fecha_egreso:   # Fecha obligatoria según el estado
            messagebox.showwarning("Aviso", "La fecha de egreso es obligatoria para alumnos en estado 'Egreso' o 'Abandono'.", parent=ventana_modificar)
            return
        try:
            # UPDATE cambia los datos del alumno cuyo DNI coincide con el del WHERE
            cursor.execute("""
                UPDATE alumnos
                SET nombre = ?, apellido = ?, nivel = ?, curso = ?,
                    fecha_ingreso = ?, fecha_egreso = ?, estado = ?
                WHERE dni = ?
            """, (nombre, apellido, nivel, curso, fecha_ingreso, fecha_egreso, estado, dni))
            conexion.commit()   # Guarda los cambios
            messagebox.showinfo("Éxito", "Datos actualizados correctamente.", parent=ventana_modificar)
            ventana_modificar.destroy()
        except Exception as e:   # Si algo falla, muestra el error
            messagebox.showerror("Error", f"No se pudo actualizar: {e}", parent=ventana_modificar)

    ttk.Button(ventana_modificar, text="Cargar datos", command=cargar_datos).pack(pady=5, ipadx=20, ipady=5)
    ttk.Button(ventana_modificar, text="Guardar cambios", command=guardar_cambios).pack(pady=5, ipadx=20, ipady=5)
    ttk.Button(ventana_modificar, text="Cerrar", command=ventana_modificar.destroy).pack(pady=5, ipadx=20, ipady=5)

# ============================================================
# VENTANA PRINCIPAL
# ============================================================
ventana = tk.Tk()  # Crea la ventana principal
ventana.title("Digitalización de Registros Académicos y Emisión de Certificados")  # Título de la ventana
ventana.geometry("800x700")  # Tamaño
ventana.configure(bg="#f7f7f7")  # Fondo gris claro

# Intenta cargar y mostrar el logo de la institución
try:
    imagen_logo = Image.open("imagen/logo.jpg")  # Abre la imagen del logo
    imagen_logo = imagen_logo.resize((150, 150))  # La redimensiona a 150x150
    logo = ImageTk.PhotoImage(imagen_logo)  # La convierte a un formato que Tkinter entiende
    tk.Label(ventana, image=logo, bg="#f7f7f7").pack(pady=20)  # La muestra en la ventana
except FileNotFoundError:
    pass  # Si no existe el logo, sigue sin mostrar nada

tk.Label(ventana, text="DIGITALIZACIÓN DE REGISTROS ACADEMICOS",  # Título del sistema
         bg="#f7f7f7", font=("Arial", 16, "bold")).pack(pady=5)
tk.Label(ventana, text="Y EMISIÓN DE CERTIFICADOS",  # Subtítulo
         bg="#f7f7f7", font=("Arial", 14, "bold")).pack(pady=5)

# Botones del menú principal: cada uno abre su ventana correspondiente
ttk.Button(ventana, text="🔍 Buscar alumno por DNI", command=abrir_buscar).pack(pady=10, ipadx=70, ipady=12)
ttk.Button(ventana, text="➕ Registrar nuevo alumno", command=abrir_registrar).pack(pady=10, ipadx=70, ipady=12)
ttk.Button(ventana, text="✏️ Modificar alumno", command=abrir_modificar).pack(pady=10, ipadx=70, ipady=12)
ttk.Button(ventana, text="💾 Copia de seguridad ahora",
           command=lambda: hacer_copia(avisar=True)).pack(pady=10, ipadx=70, ipady=12)   # Copia manual con aviso
ttk.Button(ventana, text="♻️ Restaurar copia",
           command=restaurar_copia).pack(pady=10, ipadx=70, ipady=12)
ttk.Button(ventana, text="Salir", command=ventana.quit).pack(pady=10, ipadx=70, ipady=12)
copia_automatica()   # Revisa si toca una copia y la hace

ventana.mainloop()# Mantiene la ventana abierta hasta que se cierre

# Al cerrar, libera la base de datos
cursor.close()
conexion.close()