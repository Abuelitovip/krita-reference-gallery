"""Galería de referencias: docker de Krita que muestra como miniaturas las imágenes
de una carpeta asignada (y sus subcarpetas) y se actualiza sola cuando cambian."""

import html
import json
import os
import shutil
import subprocess
import weakref

from krita import DockWidget, DockWidgetFactory, DockWidgetFactoryBase, Krita  # type: ignore
from PyQt5.QtCore import (QByteArray, QFileSystemWatcher, QLocale, QMimeData, QPoint, QPointF, QSettings, QSize,
                          QStandardPaths, Qt, QTimer, QUrl)
from PyQt5.QtGui import (QBrush, QColor, QFont, QIcon, QImage, QImageReader, QPainter, QPainterPath, QPalette, QPen, QPixmap,
                         QPolygonF)
from PyQt5.QtWidgets import (QAbstractItemView, QApplication, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFrame,
                             QFormLayout, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListView, QListWidget, QListWidgetItem,
                             QMenu, QMessageBox, QScrollArea, QSizePolicy, QSlider, QTabWidget, QToolButton, QVBoxLayout, QWidget)

EXTENSIONES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff"}
GRUPO = "galeria_referencias"
TAM_CACHE = 256          # las miniaturas se guardan a este tamaño; la vista las reduce
NO_VALIDOS = '<>:"/\\|?*'
RUTA = Qt.UserRole
LOTE = 6                 # miniaturas generadas por tic, para no congelar Krita


def a_papelera(ruta):
    """Envía un archivo a la Papelera de reciclaje de Windows; en otros sistemas, lo borra."""
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        class SHFILEOPSTRUCTW(ctypes.Structure):
            _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR),
                        ("pTo", wintypes.LPCWSTR), ("fFlags", ctypes.c_uint16), ("fAnyOperationsAborted", wintypes.BOOL),
                        ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR)]
        op = SHFILEOPSTRUCTW(None, 3, os.path.abspath(ruta) + "\0", None, 0x40 | 0x10 | 0x400 | 0x4, False, None, None)
        return ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op)) == 0 and not os.path.exists(ruta)
    try:
        os.remove(ruta)
        return True
    except OSError:
        return False


def nombre(ruta):
    return os.path.splitext(os.path.basename(ruta))[0]


def todas_las_capas(doc):
    pendientes, capas = list(doc.rootNode().childNodes()), []
    while pendientes:
        n = pendientes.pop()
        capas.append(n)
        pendientes.extend(n.childNodes())
    return capas


def renombrar_capas_nuevas(antes, nombres, intentos=25):
    """Busca durante unos segundos las capas que no estaban (Krita las añade tras el menú de soltar)
    y les pone los nombres de las imágenes arrastradas, en orden."""
    doc = Krita.instance().activeDocument()
    if doc is not None:
        nuevas = [n for n in todas_las_capas(doc) if n.uniqueId() not in antes]
        if nuevas:
            for capa, nom in zip(reversed(nuevas), nombres):
                capa.setName(nom)
            return
    if intentos > 0:
        QTimer.singleShot(200, lambda: renombrar_capas_nuevas(antes, nombres, intentos - 1))


def fecha_mod(ruta):
    try:
        return os.path.getmtime(ruta)
    except OSError:
        return 0


def escanear(raiz):
    """Devuelve (secciones, archivos, carpetas). archivos = [(seccion, ruta)]."""
    archivos, secciones, carpetas = [], set(), []
    if not raiz or not os.path.isdir(raiz):
        return [], [], []
    for dirpath, dirnames, filenames in os.walk(raiz):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
        carpetas.append(dirpath)
        rel = os.path.relpath(dirpath, raiz)
        seccion = "" if rel == "." else rel.replace(os.sep, " / ")
        for f in filenames:
            if f.startswith(".") or os.path.splitext(f)[1].lower() not in EXTENSIONES:
                continue
            archivos.append((seccion, os.path.join(dirpath, f)))
            if seccion:
                secciones.add(seccion)
    archivos.sort(key=lambda a: (a[0].lower(), nombre(a[1]).lower()))
    return sorted(secciones, key=str.lower), archivos, carpetas


def cargar_miniatura(ruta):
    lector = QImageReader(ruta)
    lector.setAutoTransform(True)
    tam = lector.size()
    if tam.isValid():
        lector.setScaledSize(tam.scaled(TAM_CACHE, TAM_CACHE, Qt.KeepAspectRatio))
    img = lector.read()
    if img.isNull():
        return None
    if img.width() > TAM_CACHE or img.height() > TAM_CACHE:  # formatos sin escalado en lectura
        img = img.scaled(TAM_CACHE, TAM_CACHE, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    # Centrar en un cuadrado para que la cuadrícula quede pareja.
    lienzo = QImage(TAM_CACHE, TAM_CACHE, QImage.Format_ARGB32_Premultiplied)
    lienzo.fill(Qt.transparent)
    p = QPainter(lienzo)
    p.drawImage((TAM_CACHE - img.width()) // 2, (TAM_CACHE - img.height()) // 2, img)
    p.end()
    return QIcon(QPixmap.fromImage(lienzo))


def icono_vacio():
    pm = QPixmap(TAM_CACHE, TAM_CACHE)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(128, 128, 128, 60))
    p.drawRoundedRect(16, 16, TAM_CACHE - 32, TAM_CACHE - 32, 18, 18)
    p.end()
    return QIcon(pm)


class ListaMiniaturas(QListWidget):
    """Cuadrícula de miniaturas; al arrastrar entrega los archivos (se pueden soltar en el lienzo)."""

    def __init__(self, padre=None):
        super().__init__(padre)
        self.setViewMode(QListView.IconMode)
        self.setResizeMode(QListView.Adjust)
        self.setMovement(QListView.Static)
        self.setWrapping(True)
        self.setUniformItemSizes(True)
        self.setSpacing(2)
        self.setWordWrap(False)
        self.setTextElideMode(Qt.ElideRight)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setDragEnabled(True)
        self.setDragDropMode(QAbstractItemView.DragOnly)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setContextMenuPolicy(Qt.CustomContextMenu)

    def mimeTypes(self):
        return ["text/uri-list"]

    def mimeData(self, items):
        datos = QMimeData()
        datos.setUrls([QUrl.fromLocalFile(i.data(RUTA)) for i in items])
        return datos

    def startDrag(self, acciones):
        # Al soltar en el lienzo, Krita abre la imagen y copia su capa, que se llama «Fondo»: se le pone
        # el nombre de la imagen a las capas nuevas que aparezcan justo después de soltar.
        rutas = [i.data(RUTA) for i in self.selectedItems()]
        doc = Krita.instance().activeDocument()
        antes = {n.uniqueId() for n in todas_las_capas(doc)} if doc is not None else set()
        super().startDrag(acciones)
        if rutas:
            renombrar_capas_nuevas(antes, [nombre(r) for r in rutas])


class PanelGaleria(DockWidget):
    def __init__(self):
        super().__init__()
        # Galería activa: un nombre de la lista de galerías; cada una tiene su carpeta, categoría y tamaño.
        self.activa = leer_ajuste("galeria_activa", "")
        self.carpeta = ""
        lista = galerias()
        if not buscar_galeria(lista, self.activa):
            self.activa = lista[0]["nombre"] if lista else ""
        g = buscar_galeria(lista, self.activa) or {}
        self.seccion_guardada = g.get("seccion", "")   # "" = todas las categorías
        self.mostrar_nombres = leer_ajuste("nombres", "true") == "true"
        tam = tamano_galeria(g)

        self.archivos = []
        self.secciones = []
        self.cache = {}          # ruta -> (fecha, QIcon)
        self.pendientes = []
        self.generacion = 0
        self.resaltar = None       # ruta de la imagen recién guardada (se marca en verde un momento)
        self.vacio = icono_vacio()

        PANELES.add(self)
        self._construir_interfaz(tam)

        # --- vigilancia de la carpeta ---
        self.vigilante = QFileSystemWatcher(self)
        self.vigilante.directoryChanged.connect(self._programar_recarga)
        self.retardo = QTimer(self)
        self.retardo.setSingleShot(True)
        self.retardo.setInterval(500)
        self.retardo.timeout.connect(self.recargar)
        self.cargador = QTimer(self)
        self.cargador.setInterval(0)
        self.cargador.timeout.connect(self._cargar_lote)
        self.fin_aviso = QTimer(self)
        self.fin_aviso.setSingleShot(True)
        self.fin_aviso.setInterval(1800)
        self.fin_aviso.timeout.connect(self._mostrar_contador)
        self.fin_resalte = QTimer(self)
        self.fin_resalte.setSingleShot(True)
        self.fin_resalte.setInterval(4000)
        self.fin_resalte.timeout.connect(self._quitar_resalte)

        self.rellenar_galerias()
        self.aplicar_tamano(tam)
        self.recargar()

    def _construir_interfaz(self, tam):
        """Crea los controles del panel con los textos del idioma activo (también al cambiar de idioma)."""
        self.setWindowTitle(t("app_title"))
        anterior = self.widget()
        base = QWidget()
        capa = QVBoxLayout(base)
        capa.setContentsMargins(2, 2, 2, 2)
        capa.setSpacing(3)

        # Fila de galerías: desplegable para cambiar de galería y botón con sus opciones.
        fila0 = QHBoxLayout()
        self.combo_galeria = QComboBox()
        self.combo_galeria.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.combo_galeria.setMinimumContentsLength(8)
        self.combo_galeria.setIconSize(QSize(16, 16))
        self.combo_galeria.setContextMenuPolicy(Qt.CustomContextMenu)
        self.combo_galeria.customContextMenuRequested.connect(
            lambda pos: self.menu_galerias(self.combo_galeria.mapToGlobal(pos)))
        self.combo_galeria.currentIndexChanged.connect(self._cambio_galeria)
        self.boton_galerias = boton("", t("tip_gallery_menu"), None, "galerias")
        self.boton_galerias.clicked.connect(
            lambda: self.menu_galerias(self.boton_galerias.mapToGlobal(QPoint(0, self.boton_galerias.height()))))
        fila0.addWidget(self.combo_galeria, 1)
        fila0.addWidget(self.boton_galerias)
        capa.addLayout(fila0)

        fila1 = QHBoxLayout()
        self.combo = QComboBox()
        self.combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.combo.setMinimumContentsLength(6)
        self.combo.setToolTip(t("tip_category"))
        self.combo.currentIndexChanged.connect(self._cambio_seccion)
        self.boton_guardar = boton("", t("tip_save"), self.guardar_desde_lienzo, "guardar")
        self.boton_recargar = boton("", t("tip_reload"), self.recargar, "recargar")
        self.boton_ayuda = boton("", t("tip_help"), self.mostrar_ayuda, "ayuda")
        fila1.addWidget(self.combo, 1)
        fila1.addWidget(self.boton_guardar)
        fila1.addWidget(self.boton_recargar)
        fila1.addWidget(self.boton_ayuda)
        capa.addLayout(fila1)

        self.buscar = QLineEdit()
        self.buscar.setPlaceholderText(t("search_placeholder"))
        self.buscar.setClearButtonEnabled(True)
        self.buscar.textChanged.connect(self.poblar)
        capa.addWidget(self.buscar)

        self.aviso = QLabel()
        self.aviso.setWordWrap(True)
        self.aviso.setAlignment(Qt.AlignCenter)
        self.aviso.setTextFormat(Qt.RichText)
        self.aviso.linkActivated.connect(self._enlace_aviso)
        self.aviso.hide()
        capa.addWidget(self.aviso)

        self.lista = ListaMiniaturas()
        self.lista.itemClicked.connect(self.al_hacer_clic)
        self.lista.customContextMenuRequested.connect(self.menu)
        capa.addWidget(self.lista, 1)

        fila3 = QHBoxLayout()
        self.deslizador = QSlider(Qt.Horizontal)
        self.deslizador.setRange(48, 256)
        self.deslizador.setValue(tam)
        self.deslizador.setToolTip(t("tip_size"))
        self.deslizador.valueChanged.connect(self.aplicar_tamano)
        self.boton_nombres = boton("", t("tip_names"), None, "nombres")
        self.boton_nombres.setCheckable(True)
        self.boton_nombres.setChecked(self.mostrar_nombres)
        self.boton_nombres.toggled.connect(self._cambio_nombres)
        self.contador = QLabel()
        self.contador.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)  # no ensancha el panel
        fila3.addWidget(self.deslizador, 1)
        fila3.addWidget(self.boton_nombres)
        fila3.addWidget(self.contador, 2)
        capa.addLayout(fila3)

        self.setWidget(base)
        if anterior is not None:
            anterior.deleteLater()

    def refrescar_idioma(self):
        """Vuelve a montar el panel en el idioma nuevo sin perder carpeta, categoría, búsqueda ni tamaño."""
        seccion = self._seccion()
        busqueda = self.buscar.text()
        tam = self.deslizador.value()
        self._construir_interfaz(tam)
        self.rellenar_galerias()
        self.seccion_guardada = seccion
        self.buscar.blockSignals(True)
        self.buscar.setText(busqueda)
        self.buscar.blockSignals(False)
        self.aplicar_tamano(tam)
        self.recargar()

    def _seccion(self):
        """Categoría elegida en el desplegable ("" = todas). No depende del idioma."""
        return self.combo.currentText() if self.combo.currentIndex() > 0 else ""

    def canvasChanged(self, canvas):
        pass

    # --- galerías ---
    def rellenar_galerias(self, renombres=None):
        """Rellena el desplegable de galerías con la lista guardada. Devuelve True si cambió la carpeta."""
        if renombres and self.activa in renombres:
            self.activa = renombres[self.activa]
        lista = galerias()
        if not buscar_galeria(lista, self.activa):
            self.activa = lista[0]["nombre"] if lista else ""
        self.combo_galeria.blockSignals(True)
        self.combo_galeria.clear()
        for g in lista:
            existe = os.path.isdir(g["carpeta"])
            self.combo_galeria.addItem(icono("carpeta" if existe else "aviso"), g["nombre"])
            consejo = g["carpeta"] if existe else t("tip_gallery_missing", folder=g["carpeta"])
            self.combo_galeria.setItemData(self.combo_galeria.count() - 1, consejo, Qt.ToolTipRole)
        if not lista:
            self.combo_galeria.addItem(t("gallery_none"))
            self.combo_galeria.setEnabled(False)
        else:
            self.combo_galeria.setEnabled(True)
            self.combo_galeria.setCurrentIndex([g["nombre"] for g in lista].index(self.activa))
        self.combo_galeria.blockSignals(False)
        g = buscar_galeria(lista, self.activa)
        carpeta = g["carpeta"] if g else ""
        self.combo_galeria.setToolTip(carpeta or t("tip_no_folder"))
        cambio = carpeta != self.carpeta
        self.carpeta = carpeta
        return cambio

    def activar_galeria(self, nombre_galeria):
        """Cambia a otra galería y recupera su categoría y su tamaño de miniaturas."""
        self.activa = nombre_galeria
        guardar_ajuste("galeria_activa", nombre_galeria)
        self.rellenar_galerias()
        guardar_ajuste("carpeta", self.carpeta)   # carpeta activa, para otros plugins (p. ej. Expresiones)
        g = buscar_galeria(galerias(), nombre_galeria) or {}
        self.seccion_guardada = g.get("seccion", "")
        self.combo.blockSignals(True)
        self.combo.clear()                       # así recargar() usa la categoría de esta galería
        self.combo.blockSignals(False)
        self.deslizador.blockSignals(True)
        self.deslizador.setValue(tamano_galeria(g))
        self.deslizador.blockSignals(False)
        self.aplicar_tamano(self.deslizador.value())
        self.recargar()

    def _cambio_galeria(self, indice):
        nombre_galeria = self.combo_galeria.itemText(indice)
        if indice >= 0 and nombre_galeria != self.activa:
            self.activar_galeria(nombre_galeria)

    def menu_galerias(self, posicion_global):
        m = QMenu(self)
        m.addAction(icono("guardar"), t("menu_gallery_new"), self.nueva_galeria)
        m.addAction(icono("carpeta"), t("menu_gallery_add"), self.anadir_galeria)
        if self.activa:
            m.addSeparator()
            titulo = m.addAction(self.activa)
            titulo.setEnabled(False)
            m.addAction(t("menu_gallery_folder"), self.cambiar_carpeta)
            m.addAction(t("menu_gallery_rename"), self.renombrar_galeria)
            ver = m.addAction(t("menu_gallery_show"), lambda: os.startfile(self.carpeta))
            ver.setEnabled(os.path.isdir(self.carpeta))
            m.addSeparator()
            m.addAction(t("menu_gallery_remove"), self.quitar_galeria)
        m.exec_(posicion_global)

    def _carpeta_de_inicio(self):
        if os.path.isdir(self.carpeta):
            return os.path.dirname(self.carpeta)
        return os.path.join(os.path.expanduser("~"), "Pictures")

    def nueva_galeria(self):
        dialogo = DialogoNuevaGaleria(self, self._carpeta_de_inicio())
        while True:
            if dialogo.exec_() != QDialog.Accepted:
                return
            nom = limpiar_nombre(dialogo.nombre.text())
            if not nom:
                QMessageBox.information(self, t("app_title"), t("msg_missing_name"))
                continue
            if buscar_galeria(galerias(), nom):
                QMessageBox.information(self, t("app_title"), t("msg_gallery_exists", name=nom))
                continue
            break
        carpeta = os.path.normpath(os.path.join(dialogo.lugar.text().strip(), nom))
        try:
            os.makedirs(carpeta, exist_ok=True)
        except OSError:
            QMessageBox.warning(self, t("app_title"), t("msg_cannot_create", folder=carpeta) + "\n\n"
                                + t("msg_windows_blocked"))
            return
        self._agregar(nom, carpeta)

    def anadir_galeria(self):
        carpeta = QFileDialog.getExistingDirectory(self, t("dlg_add_folder"), self._carpeta_de_inicio())
        if not carpeta:
            return
        carpeta = os.path.normpath(carpeta)
        lista = galerias()
        repetida = next((g for g in lista if misma_ruta(g["carpeta"], carpeta)), None)
        if repetida:
            QMessageBox.information(self, t("app_title"), t("msg_gallery_already", name=repetida["nombre"]))
            self.activar_galeria(repetida["nombre"])
            return
        base = limpiar_nombre(os.path.basename(carpeta)) or t("app_title")
        nom, n = base, 2
        while buscar_galeria(lista, nom):
            nom, n = "%s (%d)" % (base, n), n + 1
        self._agregar(nom, carpeta)

    def _agregar(self, nom, carpeta):
        lista = galerias()
        lista.append({"nombre": nom, "carpeta": carpeta, "seccion": "", "tamano": self.deslizador.value()})
        guardar_galerias(lista)
        self.activar_galeria(nom)

    def cambiar_carpeta(self):
        """Apunta la galería activa a otra carpeta; conserva nombre y ajustes. No mueve imágenes."""
        if not self.activa:
            return
        inicio = self.carpeta if os.path.isdir(self.carpeta) else self._carpeta_de_inicio()
        carpeta = QFileDialog.getExistingDirectory(self, t("dlg_change_folder", name=self.activa), inicio)
        if not carpeta:
            return
        lista = galerias()
        g = buscar_galeria(lista, self.activa)
        if g is None:
            return
        g["carpeta"] = os.path.normpath(carpeta)
        guardar_galerias(lista)
        self.activar_galeria(self.activa)

    def renombrar_galeria(self):
        if not self.activa:
            return
        viejo = self.activa
        texto, ok = QInputDialog.getText(self, t("rename_title"), t("rename_label"), QLineEdit.Normal, viejo)
        nuevo = limpiar_nombre(texto) if ok else ""
        if not nuevo or nuevo == viejo:
            return
        lista = galerias()
        if buscar_galeria(lista, nuevo):
            QMessageBox.information(self, t("app_title"), t("msg_gallery_exists", name=nuevo))
            return
        g = buscar_galeria(lista, viejo)
        if g is None:
            return
        g["nombre"] = nuevo
        self.activa = nuevo
        guardar_ajuste("galeria_activa", nuevo)
        guardar_galerias(lista, renombres={viejo: nuevo})

    def quitar_galeria(self):
        if not self.activa:
            return
        r = QMessageBox.question(self, t("app_title"), t("msg_gallery_remove", name=self.activa))
        if r != QMessageBox.Yes:
            return
        lista = [g for g in galerias() if g["nombre"] != self.activa]
        guardar_galerias(lista)
        self.activar_galeria(lista[0]["nombre"] if lista else "")

    def _enlace_aviso(self, enlace):
        acciones = {"nueva": self.nueva_galeria, "anadir": self.anadir_galeria, "carpeta": self.cambiar_carpeta}
        if enlace in acciones:
            acciones[enlace]()

    # --- carpeta y escaneo ---
    def _programar_recarga(self, _ruta=None):
        self.retardo.start()

    def recargar(self):
        secciones, self.archivos, carpetas = escanear(self.carpeta)
        self.secciones = secciones

        viejas = self.vigilante.directories()
        if viejas:
            self.vigilante.removePaths(viejas)
        if carpetas:
            self.vigilante.addPaths(carpetas)

        actual = self._seccion() if self.combo.count() else self.seccion_guardada
        if self.resaltar and actual:
            # Si la imagen nueva está en otra categoría, cambia a esa para que se vea.
            for sec, ruta in self.archivos:
                if os.path.normcase(os.path.normpath(ruta)) == self.resaltar and sec and sec != actual:
                    actual = sec
        self.combo.blockSignals(True)
        self.combo.clear()
        self.combo.addItem(t("combo_all"))
        self.combo.addItems(secciones)
        self.combo.setCurrentIndex(secciones.index(actual) + 1 if actual in secciones else 0)
        self.combo.blockSignals(False)

        if not self.carpeta:
            self._avisar(t("msg_no_folder"), [("nueva", t("menu_gallery_new")), ("anadir", t("menu_gallery_add"))])
        elif not os.path.isdir(self.carpeta):
            self._avisar(t("msg_folder_missing", name=self.activa, folder=self.carpeta),
                         [("carpeta", t("link_find_folder"))])
        elif not self.archivos:
            self._avisar(t("msg_folder_empty"))
        else:
            self.aviso.hide()
        self.poblar()

    def _avisar(self, texto, enlaces=()):
        """Muestra un aviso sobre la cuadrícula; los enlaces son (acción, texto) que se pueden pulsar."""
        cuerpo = html.escape(texto).replace("\n", "<br>")
        if enlaces:
            cuerpo += "<br>" + " · ".join('<a href="%s">%s</a>' % (a, html.escape(x)) for a, x in enlaces)
        self.aviso.setText(cuerpo)
        self.aviso.show()

    # --- cuadrícula ---
    def poblar(self, *_):
        texto = self.buscar.text().strip().lower()
        seccion = self._seccion()
        seleccion = {i.data(RUTA) for i in self.lista.selectedItems()}
        desplazamiento = self.lista.verticalScrollBar().value()

        self.generacion += 1
        self.pendientes = []
        self.lista.clear()
        nueva = None
        for sec, ruta in self.archivos:
            if seccion and sec != seccion:
                continue
            nom = nombre(ruta)
            if texto and texto not in nom.lower() and texto not in sec.lower():
                continue
            item = QListWidgetItem(nom if self.mostrar_nombres else "")
            item.setData(RUTA, ruta)
            item.setToolTip(("%s\n%s" % (nom, sec) if sec else nom) + "\n" + t("tip_thumbnail"))
            guardada = self.cache.get(ruta)
            if guardada and guardada[0] == fecha_mod(ruta):
                item.setIcon(guardada[1])
            else:
                item.setIcon(self.vacio)
                self.pendientes.append(item)
            self.lista.addItem(item)
            if ruta in seleccion:
                item.setSelected(True)
            if self.resaltar and os.path.normcase(os.path.normpath(ruta)) == self.resaltar:
                item.setBackground(QColor(67, 160, 71, 190))
                nueva = item

        self.lista.verticalScrollBar().setValue(desplazamiento)
        if nueva is not None:
            self.lista.scrollToItem(nueva, QAbstractItemView.PositionAtCenter)
            if not self.fin_resalte.isActive():
                self.fin_resalte.start()
        if not self.fin_aviso.isActive():
            self._mostrar_contador()
        if self.pendientes:
            self.cargador.start()

    def _quitar_resalte(self):
        self.resaltar = None
        for i in range(self.lista.count()):
            self.lista.item(i).setBackground(QBrush())

    def _cargar_lote(self):
        generacion = self.generacion
        for _ in range(LOTE):
            if not self.pendientes:
                self.cargador.stop()
                return
            item = self.pendientes.pop(0)
            if generacion != self.generacion:
                return
            ruta = item.data(RUTA)
            icono = cargar_miniatura(ruta)
            if icono is not None:
                self.cache[ruta] = (fecha_mod(ruta), icono)
                item.setIcon(icono)

    def aplicar_tamano(self, tam):
        self.lista.setIconSize(QSize(tam, tam))
        alto_texto = self.lista.fontMetrics().height() + 4 if self.mostrar_nombres else 0
        self.lista.setGridSize(QSize(tam + 10, tam + 8 + alto_texto))
        actualizar_galeria(self.activa, tamano=tam)

    def _cambio_seccion(self, _indice):
        actualizar_galeria(self.activa, seccion=self._seccion())
        self.poblar()

    def _cambio_nombres(self, activo):
        self.mostrar_nombres = activo
        guardar_ajuste("nombres", "true" if activo else "false")
        self.aplicar_tamano(self.deslizador.value())
        self.poblar()

    # --- acciones ---
    def mostrar_ayuda(self):
        # Si se cambia de idioma dentro de la ayuda, se cierra y se vuelve a abrir ya traducida
        # (con un pequeño retardo, porque el botón que la abrió se ha sustituido por uno traducido).
        dialogo = DialogoAyuda(self)
        dialogo.exec_()
        if dialogo.reabrir:
            QTimer.singleShot(0, self.mostrar_ayuda)

    def _mostrar_contador(self):
        self.contador.setText(t("bar_count", count=self.lista.count()))

    def al_hacer_clic(self, item):
        # Clic normal: solo esa. Ctrl/Mayús+clic: todas las seleccionadas, en orden de la cuadrícula.
        rutas = [self.lista.item(i).data(RUTA) for i in range(self.lista.count())
                 if self.lista.item(i).isSelected()]
        if not rutas:
            rutas = [item.data(RUTA)]
        self.copiar_nombres(rutas)

    def _rutas_seleccionadas(self):
        return [i.data(RUTA) for i in self.lista.selectedItems()]

    def menu(self, posicion):
        item = self.lista.itemAt(posicion)
        if item is None:
            return
        if not item.isSelected():
            self.lista.clearSelection()
            item.setSelected(True)
        rutas = self._rutas_seleccionadas()
        m = QMenu(self)
        m.addAction(t("menu_copy_name") if len(rutas) == 1 else t("menu_copy_names"),
                    lambda: self.copiar_nombres(rutas))
        m.addAction(t("menu_copy_image"), lambda: self.copiar_imagen(item.data(RUTA)))
        m.addSeparator()
        m.addAction(t("menu_insert_layer"), lambda: self.insertar_capas(rutas))
        m.addAction(t("menu_open_document"), lambda: self.abrir(rutas))
        m.addAction(t("menu_show_in_explorer"), lambda: self.explorador(item.data(RUTA)))
        m.addSeparator()
        m.addAction(t("menu_delete") if len(rutas) == 1 else t("menu_delete_n", n=len(rutas)),
                    lambda: self.eliminar(rutas))
        m.exec_(self.lista.viewport().mapToGlobal(posicion))

    def eliminar(self, rutas):
        """Manda las imágenes a la Papelera (se pueden recuperar)."""
        texto = t("msg_delete", name=nombre(rutas[0])) if len(rutas) == 1 else t("msg_delete_n", n=len(rutas))
        if QMessageBox.question(self, t("app_title"), texto) != QMessageBox.Yes:
            return
        fallos = [r for r in rutas if not a_papelera(r)]
        if fallos:
            QMessageBox.warning(self, t("app_title"), t("msg_delete_failed", name=", ".join(nombre(r) for r in fallos)))
        self.recargar()

    def copiar_nombres(self, rutas):
        texto = ", ".join(nombre(r) for r in rutas)
        QApplication.clipboard().setText(texto)
        self.contador.setText(t("bar_copied", text=texto))
        self.contador.setToolTip(texto)
        self.fin_aviso.start()

    def copiar_imagen(self, ruta):
        # Luego en Krita: Editar > Pegar como imagen de referencia (Ctrl+Mayús+R)
        QApplication.clipboard().setImage(QImage(ruta))

    def insertar_capas(self, rutas):
        doc = Krita.instance().activeDocument()
        if doc is None:
            QMessageBox.information(self, t("app_title"), t("msg_open_document_first"))
            return
        for ruta in rutas:
            if doc.colorModel() == "RGBA" and doc.colorDepth() == "U8":
                img = QImage(ruta).convertToFormat(QImage.Format_ARGB32)  # en memoria: B,G,R,A como Krita
                if img.isNull():
                    continue
                capa = doc.createNode(nombre(ruta), "paintlayer")
                datos = img.constBits().asstring(img.sizeInBytes())
                x = max(0, (doc.width() - img.width()) // 2)
                y = max(0, (doc.height() - img.height()) // 2)
                capa.setPixelData(QByteArray(datos), x, y, img.width(), img.height())
            else:
                capa = doc.createFileLayer(nombre(ruta), ruta, "None")
            doc.rootNode().addChildNode(capa, None)
        doc.refreshProjection()

    def abrir(self, rutas):
        k = Krita.instance()
        ventana = k.activeWindow()
        for ruta in rutas:
            doc = k.openDocument(ruta)
            if doc is not None and ventana is not None:
                ventana.addView(doc)

    def explorador(self, ruta):
        subprocess.Popen(["explorer", "/select,", os.path.normpath(ruta)])

    # --- guardar desde el lienzo ---
    def guardar_desde_lienzo(self):
        k = Krita.instance()
        doc = k.activeDocument()
        if doc is None:
            QMessageBox.information(self, t("app_title"), t("msg_no_document"))
            return
        if not self.carpeta or not os.path.isdir(self.carpeta):
            QMessageBox.information(self, t("app_title"), t("msg_choose_folder_first"))
            return

        img, origen = capturar(doc)
        if img is None or img.isNull():
            QMessageBox.warning(self, t("app_title"), t("msg_empty_selection"))
            return

        dialogo = DialogoGuardar(self, self.secciones, self._seccion(),
                                 origen, img.width(), img.height())
        while True:
            if dialogo.exec_() != QDialog.Accepted:
                return
            nom = limpiar_nombre(dialogo.nombre.text())
            if nom:
                break
            QMessageBox.information(self, t("app_title"), t("msg_missing_name"))

        seccion = dialogo.seccion.currentText().strip()
        partes = [limpiar_nombre(p) for p in seccion.split("/")] if seccion and seccion != t("save_main_folder") else []
        destino = os.path.join(self.carpeta, *[p for p in partes if p])
        ruta = os.path.join(destino, nom + ".png")

        if os.path.exists(ruta):
            r = QMessageBox.question(self, t("app_title"), t("msg_already_exists", name=nom))
            if r != QMessageBox.Yes:
                return
        try:
            os.makedirs(destino, exist_ok=True)
        except OSError:
            QMessageBox.warning(self, t("app_title"), t("msg_windows_blocked"))
            return
        if not img.save(ruta, "PNG"):
            QMessageBox.warning(self, t("app_title"), t("msg_windows_blocked"))
            return

        self.cache.pop(ruta, None)
        self.resaltar = os.path.normcase(os.path.normpath(ruta))
        self.fin_resalte.start()  # por si no llega a verse, el resalte caduca igual
        self.contador.setText(t("bar_saved", name=nom))
        self.contador.setToolTip(ruta)
        self.fin_aviso.start()
        self._programar_recarga()


class DialogoAyuda(QDialog):
    def __init__(self, padre=None):
        super().__init__(padre)
        self.reabrir = False   # True si se cambia de idioma: el panel la vuelve a abrir traducida
        self.setWindowTitle(t("help_window_title"))
        fuente = QFont(self.font())
        if fuente.pointSizeF() > 0:
            fuente.setPointSizeF(fuente.pointSizeF() * 1.25)
        self.setFont(fuente)
        self.fuente = fuente

        pestanas = QTabWidget()
        pestanas.setIconSize(QSize(22, 22))

        # Pestaña «Estado»: su icono resume todo (verde, naranja o rojo).
        estado = estado_instalacion(getattr(padre, "activa", ""), getattr(padre, "carpeta", ""),
                                    len(getattr(padre, "archivos", [])))
        tipos = {tipo for tipo, _ in estado}
        resumen = "mal" if "mal" in tipos else ("aviso" if "aviso" in tipos else "ok")
        pagina, capa = self._pagina(t("status_title"))
        intro = QLabel(t("status_intro"))
        intro.setWordWrap(True)
        capa.addWidget(intro)
        caja = QFrame()
        caja.setFrameShape(QFrame.StyledPanel)
        capa_caja = QVBoxLayout(caja)
        capa_caja.setContentsMargins(10, 8, 10, 8)
        capa_caja.setSpacing(6)
        for tipo, texto in estado:
            capa_caja.addLayout(self._fila(tipo, texto, 22))
        capa.addWidget(caja)
        leyenda = QLabel(t("status_legend"))
        leyenda.setWordWrap(True)
        leyenda.setEnabled(False)
        capa.addWidget(leyenda)

        # Idioma: automático (el de Krita) o uno elegido a mano; cualquiera puede añadir el suyo.
        capa.addSpacing(8)
        fila_idioma = QHBoxLayout()
        fila_idioma.addWidget(QLabel(t("lang_label")))
        combo_idioma = QComboBox()
        combo_idioma.addItem(t("lang_auto"), "")
        for codigo, nombre_idioma in idiomas_disponibles().items():
            combo_idioma.addItem("%s (%s)" % (nombre_idioma, codigo), codigo)
        manual = leer_ajuste("idioma", "")
        combo_idioma.setCurrentIndex(max(0, combo_idioma.findData(manual)))
        fila_idioma.addWidget(combo_idioma, 1)
        boton_carpeta_idiomas = QToolButton()
        boton_carpeta_idiomas.setText(t("lang_open_folder"))
        boton_carpeta_idiomas.setIcon(icono("carpeta"))
        boton_carpeta_idiomas.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        boton_carpeta_idiomas.clicked.connect(lambda: os.startfile(CARPETA_IDIOMAS))
        fila_idioma.addWidget(boton_carpeta_idiomas)
        capa.addLayout(fila_idioma)
        nota_idioma = QLabel(t("lang_note"))
        nota_idioma.setWordWrap(True)
        nota_idioma.setTextFormat(Qt.RichText)
        nota_idioma.setEnabled(False)
        capa.addWidget(nota_idioma)

        def cambio_idioma(_indice):
            cambiar_idioma(combo_idioma.currentData() or "")
            self.reabrir = True
            self.accept()
        combo_idioma.currentIndexChanged.connect(cambio_idioma)
        capa.addStretch(1)
        pestanas.addTab(pagina, icono(resumen), t("status_tab"))

        nombre_estilo = nombre_estilo_instalado()
        capa = None
        for tipo, clave, nombre_icono in AYUDA:
            if tipo == "pestana":
                if capa is not None:
                    capa.addStretch(1)
                pagina, capa = self._pagina(t(clave + "_title"))
                pestanas.addTab(pagina, icono(nombre_icono), t(clave + "_tab"))
            elif tipo == "apartado":
                titulo = t(clave)
                capa.addSpacing(8)
                apartado = QHBoxLayout()
                apartado.setSpacing(10)
                dibujo = QLabel()
                dibujo.setPixmap(icono(nombre_icono).pixmap(40, 40))
                texto_apartado = QLabel(titulo)
                f = QFont(self.fuente)
                f.setBold(True)
                texto_apartado.setFont(f)
                apartado.addWidget(dibujo)
                apartado.addWidget(texto_apartado, 1)
                capa.addLayout(apartado)
            else:
                capa.addLayout(self._fila(nombre_icono, t(clave, style=html.escape(nombre_estilo)), 26))
        if capa is not None:
            capa.addStretch(1)

        botones = QDialogButtonBox(QDialogButtonBox.Ok)
        botones.accepted.connect(self.accept)
        principal = QVBoxLayout(self)
        principal.addWidget(pestanas, 1)
        principal.addWidget(botones)
        # Ancho suficiente para que se vean todas las pestañas sin flechas.
        self.resize(max(680, pestanas.tabBar().sizeHint().width() + 60), 480)

    def _pagina(self, titulo):
        """Página de pestaña desplazable con su título; devuelve (página, capa donde añadir filas)."""
        contenido = QWidget()
        capa = QVBoxLayout(contenido)
        capa.setContentsMargins(18, 14, 18, 14)
        capa.setSpacing(10)
        etiqueta = QLabel(titulo)
        f = QFont(self.fuente)
        f.setBold(True)
        f.setPointSizeF(self.fuente.pointSizeF() * 1.15)
        etiqueta.setFont(f)
        capa.addWidget(etiqueta)
        desplazar = QScrollArea()
        desplazar.setWidgetResizable(True)
        desplazar.setFrameShape(QFrame.NoFrame)
        desplazar.setWidget(contenido)
        return desplazar, capa

    def _fila(self, clave, texto, lado):
        fila = QHBoxLayout()
        fila.setSpacing(10)
        marca = QLabel()
        marca.setFixedWidth(lado + 4)
        marca.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        if clave:
            marca.setPixmap(icono(clave).pixmap(lado, lado))
        else:
            marca.setText("•")
        etiqueta = QLabel(texto)
        etiqueta.setWordWrap(True)
        etiqueta.setTextFormat(Qt.RichText)
        etiqueta.setOpenExternalLinks(True)
        fila.addWidget(marca)
        fila.addWidget(etiqueta, 1)
        return fila


def boton(texto, ayuda, accion, nombre_icono=None):
    """QToolButton con un icono de color (y texto al lado si lo tiene)."""
    b = QToolButton()
    b.setToolTip(ayuda)
    if nombre_icono:
        b.setIcon(icono(nombre_icono))
        b.setIconSize(QSize(22, 22))
    if texto:
        b.setText(texto)
        b.setToolButtonStyle(Qt.ToolButtonTextBesideIcon if nombre_icono else Qt.ToolButtonTextOnly)
    if accion is not None:
        b.clicked.connect(accion)
    return b


def icono(nombre):
    """Dibuja con código los iconos de color de la galería (64x64; Qt los reduce sin perder nitidez)."""
    pix = QPixmap(64, 64)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.TextAntialiasing)
    blanco = QColor(255, 255, 255)

    def circulo(color):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(color))
        p.drawEllipse(2, 2, 60, 60)

    def letra(texto, tam):
        f = QFont(QApplication.font())
        f.setPixelSize(tam)
        f.setBold(True)
        p.setFont(f)
        p.setPen(blanco)
        p.drawText(pix.rect(), Qt.AlignCenter, texto)

    if nombre == "guardar":            # verde con un "+"
        circulo("#43a047")
        p.setPen(QPen(blanco, 9, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(32, 17, 32, 47)
        p.drawLine(17, 32, 47, 32)
    elif nombre == "recargar":         # azul con flecha circular
        circulo("#1e88e5")
        p.setPen(QPen(blanco, 7, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        p.drawArc(17, 17, 30, 30, 100 * 16, 290 * 16)
        p.setPen(Qt.NoPen)
        p.setBrush(blanco)
        p.drawPolygon(QPolygonF([QPointF(27, 8), QPointF(40, 17), QPointF(27, 26)]))
    elif nombre == "ayuda":            # ámbar con "?"
        circulo("#f9a825")
        letra("?", 44)
    elif nombre == "nombres":          # morado con "Aa"
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#8e5bd6"))
        p.drawRoundedRect(2, 8, 60, 48, 10, 10)
        letra("Aa", 30)
    elif nombre == "ok":               # estado: verde con ✓
        circulo("#43a047")
        p.setPen(QPen(blanco, 8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        p.drawPolyline(QPolygonF([QPointF(18, 33), QPointF(28, 43), QPointF(46, 22)]))
    elif nombre == "aviso":            # estado: naranja con "!"
        circulo("#fb8c00")
        letra("!", 44)
    elif nombre == "mal":              # estado: rojo con ✗
        circulo("#e53935")
        p.setPen(QPen(blanco, 8, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(21, 21, 43, 43)
        p.drawLine(43, 21, 21, 43)
    elif nombre == "tab_raton":        # pestaña Ratón: rosa con un ratón blanco
        circulo("#d81b60")
        p.setPen(Qt.NoPen)
        p.setBrush(blanco)
        p.drawRoundedRect(22, 12, 20, 40, 10, 10)
        p.setPen(QPen(QColor("#d81b60"), 3))
        p.drawLine(32, 12, 32, 28)
        p.drawLine(22, 28, 42, 28)
    elif nombre in ("raton_izq", "raton_der"):   # ratón con el botón izquierdo o derecho pulsado
        izquierdo = nombre == "raton_izq"
        color = QColor("#d81b60" if izquierdo else "#00897b")
        borde = QPen(QColor("#5a5a5a"), 3, Qt.SolidLine, Qt.RoundCap)
        cuerpo = QPainterPath()
        cuerpo.addRoundedRect(18, 8, 28, 52, 14, 14)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#ececec"))
        p.drawPath(cuerpo)
        p.save()
        p.setClipRect(18 if izquierdo else 32, 8, 14, 20)   # solo el botón pulsado
        p.setBrush(color)
        p.drawPath(cuerpo)
        p.restore()
        p.setPen(borde)
        p.setBrush(Qt.NoBrush)
        p.drawPath(cuerpo)
        p.drawLine(32, 8, 32, 28)
        p.drawLine(18, 28, 46, 28)
        p.setPen(QPen(color, 3, Qt.SolidLine, Qt.RoundCap))   # rayitas de «clic»
        for x1, y1, x2, y2 in ((14, 12, 7, 7), (19, 5, 15, 0), (12, 20, 4, 19)):
            if izquierdo:
                p.drawLine(x1, y1, x2, y2)
            else:
                p.drawLine(64 - x1, y1, 64 - x2, y2)
    elif nombre == "tab_botones":      # pestaña Botones: índigo con cuadrícula de 4 botones
        circulo("#3949ab")
        p.setPen(Qt.NoPen)
        p.setBrush(blanco)
        for x in (17, 34):
            for y in (17, 34):
                p.drawRoundedRect(x, y, 13, 13, 3, 3)
    elif nombre == "tab_ia":           # pestaña Crear con IA: morado con destellos
        circulo("#8e24aa")
        p.setPen(Qt.NoPen)
        p.setBrush(blanco)
        for cx, cy, r in ((29, 35, 17), (45, 19, 8)):
            c = r * 0.28
            p.drawPolygon(QPolygonF([QPointF(cx, cy - r), QPointF(cx + c, cy - c), QPointF(cx + r, cy),
                                     QPointF(cx + c, cy + c), QPointF(cx, cy + r), QPointF(cx - c, cy + c),
                                     QPointF(cx - r, cy), QPointF(cx - c, cy - c)]))
    elif nombre == "tab_web":          # pestaña Web de ideas: azul con un globo terráqueo
        circulo("#1e88e5")
        p.setPen(QPen(blanco, 3))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(14, 14, 36, 36)
        p.drawEllipse(24, 14, 16, 36)
        p.drawLine(14, 32, 50, 32)
    elif nombre == "galerias":         # varias galerías: verde azulado con dos cuadros apilados
        circulo("#00897b")
        p.setPen(QPen(blanco, 4))
        p.setBrush(QColor("#00897b"))
        p.drawRoundedRect(14, 14, 26, 22, 4, 4)
        p.setBrush(blanco)
        p.drawRoundedRect(24, 26, 26, 22, 4, 4)
    elif nombre == "carpeta":          # carpeta amarilla
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#d99a1e"))
        p.drawRoundedRect(4, 12, 26, 14, 4, 4)
        p.drawRoundedRect(4, 18, 56, 38, 5, 5)
        p.setBrush(QColor("#f6c143"))
        p.drawRoundedRect(4, 25, 56, 31, 5, 5)
    p.end()
    return QIcon(pix)


def limpiar_nombre(texto):
    limpio = "".join("_" if (c in NO_VALIDOS or ord(c) < 32) else c for c in texto)
    return limpio.strip().rstrip(". ")


def capturar(doc):
    """Imagen visible del documento: el recuadro de la selección (con su forma) o el lienzo completo."""
    sel = doc.selection()
    if sel is not None and sel.width() > 0 and sel.height() > 0:
        x0, y0 = max(0, sel.x()), max(0, sel.y())
        x1 = min(doc.width(), sel.x() + sel.width())
        y1 = min(doc.height(), sel.y() + sel.height())
        origen = t("save_from_selection")
    else:
        sel = None
        x0, y0, x1, y1 = 0, 0, doc.width(), doc.height()
        origen = t("save_from_canvas")
    w, h = x1 - x0, y1 - y0
    if w <= 0 or h <= 0:
        return None, origen

    doc.waitForDone()
    img = doc.projection(x0, y0, w, h)
    if img is None or img.isNull():
        return None, origen
    img = img.convertToFormat(QImage.Format_ARGB32_Premultiplied)

    if sel is not None:
        # Recortar con la forma de la selección (lazo, elipse…): fuera de ella queda transparente.
        mascara = QImage(sel.pixelData(x0, y0, w, h).data(), w, h, w, QImage.Format_Alpha8).copy()
        p = QPainter(img)
        p.setCompositionMode(QPainter.CompositionMode_DestinationIn)
        p.drawImage(0, 0, mascara)
        p.end()
    return img, origen


class DialogoGuardar(QDialog):
    def __init__(self, padre, secciones, seccion_actual, origen, ancho, alto):
        super().__init__(padre)
        self.setWindowTitle(t("save_title"))
        form = QFormLayout(self)
        form.addRow(QLabel("%s · %d × %d px" % (origen, ancho, alto)))
        self.nombre = QLineEdit()
        self.nombre.setPlaceholderText(t("save_name_example"))
        self.nombre.setMinimumWidth(240)
        form.addRow(t("save_name_label"), self.nombre)
        self.seccion = QComboBox()
        self.seccion.setEditable(True)  # escribir un nombre nuevo crea esa subcarpeta
        self.seccion.addItem(t("save_main_folder"))
        self.seccion.addItems(secciones)
        # 0 = carpeta principal; si se está viendo una categoría, se propone esa.
        self.seccion.setCurrentIndex(secciones.index(seccion_actual) + 1 if seccion_actual in secciones else 0)
        self.seccion.setToolTip(t("tip_save_category"))
        form.addRow(t("save_category_label"), self.seccion)
        botones = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        botones.accepted.connect(self.accept)
        botones.rejected.connect(self.reject)
        form.addRow(botones)
        self.nombre.setFocus()


class DialogoNuevaGaleria(QDialog):
    """Pide el nombre de la galería y dónde crear su carpeta (por defecto, junto a la galería activa)."""

    def __init__(self, padre, lugar):
        super().__init__(padre)
        self.setWindowTitle(t("new_gallery_title"))
        form = QFormLayout(self)
        self.nombre = QLineEdit()
        self.nombre.setMinimumWidth(260)
        form.addRow(t("new_gallery_name"), self.nombre)
        fila = QHBoxLayout()
        self.lugar = QLineEdit(lugar)
        examinar = QToolButton()
        examinar.setIcon(icono("carpeta"))
        examinar.clicked.connect(self._examinar)
        fila.addWidget(self.lugar, 1)
        fila.addWidget(examinar)
        form.addRow(t("new_gallery_place"), fila)
        self.resultado = QLabel()
        self.resultado.setEnabled(False)
        self.resultado.setWordWrap(True)
        form.addRow(self.resultado)
        botones = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        botones.accepted.connect(self.accept)
        botones.rejected.connect(self.reject)
        form.addRow(botones)
        self.nombre.textChanged.connect(self._actualizar)
        self.lugar.textChanged.connect(self._actualizar)
        self._actualizar()
        self.nombre.setFocus()

    def _examinar(self):
        carpeta = QFileDialog.getExistingDirectory(self, t("dlg_choose_place"), self.lugar.text())
        if carpeta:
            self.lugar.setText(os.path.normpath(carpeta))

    def _actualizar(self, *_):
        nom = limpiar_nombre(self.nombre.text()) or "…"
        self.resultado.setText(t("new_gallery_hint", folder=os.path.join(self.lugar.text().strip(), nom)))


ESTILO_ARCHIVO = "galeria-maniqui.json"   # nombre del estilo dentro de la carpeta de AI Diffusion


def rutas_ia():
    """(carpeta del plugin AI Diffusion, carpeta de sus estilos), deducidas de dónde está este plugin."""
    pykrita = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return (os.path.join(pykrita, "ai_diffusion"),
            os.path.join(os.path.dirname(pykrita), "ai_diffusion", "styles"))


def instalar_estilo():
    """Si está Krita AI Diffusion y falta el estilo de maniquí, lo añade a sus estilos con el nombre
    en el idioma actual. Nunca sobrescribe: si ya existe (o el usuario lo cambió), no lo toca."""
    plugin_ia, estilos = rutas_ia()
    destino = os.path.join(estilos, ESTILO_ARCHIVO)
    if not os.path.isdir(plugin_ia) or os.path.exists(destino):
        return
    estilo = leer_json(os.path.join(os.path.dirname(os.path.abspath(__file__)), "estilo_maniqui.json"))
    if not estilo:
        return
    estilo["name"] = t("style_name")
    try:
        os.makedirs(estilos, exist_ok=True)
        with open(destino, "w", encoding="utf-8") as f:
            json.dump(estilo, f, ensure_ascii=False, indent=4)
    except OSError:
        pass


def nombre_estilo_instalado():
    """Nombre con que aparece el estilo en AI Diffusion (el instalado manda: el usuario puede renombrarlo)."""
    _, estilos = rutas_ia()
    return leer_json(os.path.join(estilos, ESTILO_ARCHIVO)).get("name") or t("style_name")


def leer_json(ruta):
    try:
        with open(ruta, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def estado_instalacion(nombre_galeria, carpeta, num_imagenes):
    """Filas (tipo, texto) del resumen de la ayuda. tipo: ok (verde), aviso (naranja), mal (rojo)."""
    filas = []
    if carpeta and os.path.isdir(carpeta):
        filas.append(("ok", t("status_folder", name=html.escape(nombre_galeria), folder=html.escape(carpeta),
                              count=num_imagenes)))
    else:
        filas.append(("mal", t("status_no_folder")))
    num_galerias = len(galerias())
    if num_galerias > 1:
        filas.append(("ok", t("status_galleries", count=num_galerias)))

    plugin_ia, estilos = rutas_ia()
    if not os.path.isdir(plugin_ia):
        filas.append(("mal", t("status_ai_missing")))
        return filas
    filas.append(("ok", t("status_ai_ok")))

    nombre_estilo = html.escape(nombre_estilo_instalado())
    if os.path.exists(os.path.join(estilos, ESTILO_ARCHIVO)):
        filas.append(("ok", t("status_style_ok", style=html.escape(nombre_estilo))))
    else:
        filas.append(("aviso", t("status_style_missing", style=html.escape(nombre_estilo))))

    estilo = leer_json(os.path.join(os.path.dirname(os.path.abspath(__file__)), "estilo_maniqui.json"))
    modelo = (estilo.get("checkpoints") or ["dreamshaper_8.safetensors"])[0]
    ajustes = leer_json(os.path.join(os.path.dirname(estilos), "settings.json"))
    servidor = ajustes.get("server_path", "") if ajustes.get("server_mode", "managed") == "managed" else ""
    tiene_modelo = bool(servidor) and any(
        os.path.isfile(os.path.join(servidor, *sub, modelo))
        for sub in (("models", "checkpoints"), ("ComfyUI", "models", "checkpoints")))
    filas.append(("ok", t("status_model_ok")) if tiene_modelo else ("aviso", t("status_model_missing")))
    return filas


# --- preferencias ---
# Se guardan en un archivo propio (…/krita/galeria_referencias.json) en vez de con writeSetting de Krita,
# que en algunas instalaciones no llega a escribirse en disco.
RUTA_AJUSTES = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                            "galeria_referencias.json")


def leer_ajuste(clave, defecto=""):
    valor = leer_json(RUTA_AJUSTES).get(clave)
    if valor is None:   # compatibilidad: lo que hubiera guardado Krita antes
        valor = Krita.instance().readSetting(GRUPO, clave, defecto)
    return str(valor)


def guardar_ajuste(clave, valor):
    datos = leer_json(RUTA_AJUSTES)
    datos[clave] = str(valor)
    escribir_ajustes(datos)


def escribir_ajustes(datos):
    try:
        with open(RUTA_AJUSTES, "w", encoding="utf-8") as f:
            json.dump(datos, f, ensure_ascii=False, indent=4)
    except OSError:
        pass


# --- lista de galerías ---
# En el archivo de ajustes: "galerias" = [{"nombre", "carpeta", "seccion", "tamano"}], "galeria_activa" = nombre
# y "carpeta" = carpeta de la galería activa (la leen otros plugins, como el de Expresiones).
def galerias():
    """Lista de galerías guardada. La primera vez la crea a partir de la carpeta única de versiones anteriores."""
    datos = leer_json(RUTA_AJUSTES)
    lista = datos.get("galerias")
    if isinstance(lista, list):
        return [g for g in lista if isinstance(g, dict) and g.get("nombre") and isinstance(g.get("carpeta"), str)]
    carpeta = leer_ajuste("carpeta", "")
    if not carpeta:
        por_defecto = os.path.join(os.path.expanduser("~"), "Pictures", "Referencias")
        carpeta = por_defecto if os.path.isdir(por_defecto) else ""
    if not carpeta:
        return []
    g = {"nombre": limpiar_nombre(os.path.basename(os.path.normpath(carpeta))) or "Referencias",
         "carpeta": carpeta, "seccion": leer_ajuste("seccion", ""), "tamano": tamano_galeria({"tamano": leer_ajuste("tamano", "110")})}
    datos["galerias"] = [g]
    datos["galeria_activa"] = g["nombre"]
    datos["carpeta"] = carpeta
    escribir_ajustes(datos)
    return [g]


def buscar_galeria(lista, nombre_galeria):
    return next((g for g in lista if g["nombre"] == nombre_galeria), None) if nombre_galeria else None


def tamano_galeria(g):
    try:
        return max(48, min(256, int(g.get("tamano", 110))))
    except (TypeError, ValueError):
        return 110


def misma_ruta(a, b):
    return os.path.normcase(os.path.normpath(a)) == os.path.normcase(os.path.normpath(b))


def guardar_galerias(lista, renombres=None):
    """Guarda la lista y actualiza los paneles abiertos (uno por ventana de Krita)."""
    datos = leer_json(RUTA_AJUSTES)
    datos["galerias"] = lista
    activa = buscar_galeria(lista, datos.get("galeria_activa", ""))
    datos["carpeta"] = activa["carpeta"] if activa else ""
    escribir_ajustes(datos)
    for panel in list(PANELES):
        try:
            if panel.rellenar_galerias(renombres):
                panel.recargar()
        except RuntimeError:   # panel ya cerrado por Krita
            PANELES.discard(panel)


def actualizar_galeria(nombre_galeria, **campos):
    """Guarda en la galería sus ajustes propios (categoría, tamaño) sin avisar a los paneles."""
    if not nombre_galeria:
        return
    datos = leer_json(RUTA_AJUSTES)
    for g in datos.get("galerias") or []:
        if isinstance(g, dict) and g.get("nombre") == nombre_galeria:
            if all(g.get(k) == v for k, v in campos.items()):
                return
            g.update(campos)
            escribir_ajustes(datos)
            return


def galeria_activa():
    """(nombre, carpeta) de la galería activa. Pensado para otros plugins: from galeria_referencias.galeria import ..."""
    datos = leer_json(RUTA_AJUSTES)
    g = buscar_galeria(galerias(), datos.get("galeria_activa", ""))
    return (g["nombre"], g["carpeta"]) if g else ("", "")


# --- idiomas ---
# Cada archivo de la carpeta «idiomas» (es.json, en.json…) trae los textos de un idioma.
# Para añadir uno basta con copiar en.json, renombrarlo y traducirlo.
CARPETA_IDIOMAS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "idiomas")
_IDIOMA = None
PANELES = weakref.WeakSet()   # paneles abiertos (uno por ventana de Krita), para traducirlos al momento


def cambiar_idioma(codigo):
    """Guarda el idioma elegido ("" = automático) y traduce al momento todos los paneles abiertos."""
    global _IDIOMA
    guardar_ajuste("idioma", codigo)
    _IDIOMA = None
    for panel in list(PANELES):
        try:
            panel.refrescar_idioma()
        except RuntimeError:   # panel ya cerrado por Krita
            PANELES.discard(panel)


def _normalizar(codigo):
    return str(codigo).strip().lower().replace("-", "_")


def idiomas_disponibles():
    """{código: nombre visible} de los archivos de la carpeta de idiomas."""
    res = {}
    try:
        archivos = sorted(os.listdir(CARPETA_IDIOMAS))
    except OSError:
        return res
    for archivo in archivos:
        if archivo.lower().endswith(".json"):
            codigo = _normalizar(archivo[:-5])
            res[codigo] = leer_json(os.path.join(CARPETA_IDIOMAS, archivo)).get("_language", codigo)
    return res


def idiomas_de_krita():
    """Idiomas de la interfaz de Krita por orden de preferencia. Krita puede estar en un idioma distinto
    al de Windows: primero se mira el que se eligió en Krita (Preferencias → Cambiar idioma de la aplicación)."""
    lista = []
    config = QStandardPaths.writableLocation(QStandardPaths.GenericConfigLocation)
    valor = QSettings(os.path.join(config, "klanguageoverridesrc"), QSettings.IniFormat).value("Language/krita", "")
    if isinstance(valor, (list, tuple)):
        valor = ":".join(valor)
    lista += [v for v in str(valor or "").split(":") if v]
    lista += [v for v in os.environ.get("LANGUAGE", "").split(":") if v]
    lista.append(QLocale().name())                  # Krita ajusta el idioma por defecto al suyo
    lista += list(QLocale.system().uiLanguages())   # último recurso: el idioma de Windows
    return lista


def codigo_idioma():
    disponibles = idiomas_disponibles()
    manual = leer_ajuste("idioma", "")
    for candidato in ([manual] if manual else []) + idiomas_de_krita():
        c = _normalizar(candidato)
        for prueba in (c, c.split("_")[0]):
            if prueba in disponibles:
                return prueba
    return "en" if "en" in disponibles else "es"


def idioma():
    """Textos del idioma activo: {identificador: texto}. Lo que falte en un archivo incompleto sale en inglés.
    Las claves que empiezan por «_» son notas para quien traduce y no se usan."""
    global _IDIOMA
    if _IDIOMA is None:
        codigo = codigo_idioma()
        textos = {}
        for c in ("es", "en", codigo):              # el último manda
            datos = leer_json(os.path.join(CARPETA_IDIOMAS, c + ".json"))
            textos.update({k: v for k, v in datos.items() if not k.startswith("_") and isinstance(v, str)})
        _IDIOMA = {"codigo": codigo, "textos": textos}
    return _IDIOMA


def t(clave, **datos):
    """Texto traducido; los {nombre} del texto se rellenan con «datos» (p. ej. t("bar_saved", name=nom))."""
    texto = idioma()["textos"].get(clave, clave)
    if datos:
        try:
            return texto.format(**datos)
        except (KeyError, IndexError, ValueError):   # llaves mal escritas en una traducción
            return texto
    return texto


# Estructura de la ayuda; los textos están en los archivos de idioma.
# ("pestana", clave, icono) usa los textos clave_tab y clave_title; ("apartado", clave, icono) es un
# título con dibujo grande; ("fila", clave, icono) es una línea, con icono pequeño o viñeta si va vacío.
AYUDA = [
    ("pestana", "help_mouse", "tab_raton"),
    ("apartado", "help_left_title", "raton_izq"),
    ("fila", "help_left_1", ""),
    ("fila", "help_left_2", ""),
    ("fila", "help_left_3", ""),
    ("fila", "help_left_4", ""),
    ("apartado", "help_right_title", "raton_der"),
    ("fila", "help_right_1", ""),
    ("fila", "help_right_2", ""),
    ("pestana", "help_buttons", "tab_botones"),
    ("fila", "help_btn_folder", "carpeta"),
    ("fila", "help_btn_save", "guardar"),
    ("fila", "help_btn_reload", "recargar"),
    ("fila", "help_btn_names", "nombres"),
    ("fila", "help_btn_help", "ayuda"),
    ("fila", "help_btn_other", ""),
    ("pestana", "help_galleries", "galerias"),
    ("fila", "help_galleries_1", ""),
    ("fila", "help_galleries_2", ""),
    ("fila", "help_galleries_3", ""),
    ("fila", "help_galleries_4", ""),
    ("pestana", "help_categories", "carpeta"),
    ("fila", "help_categories_1", ""),
    ("fila", "help_categories_2", ""),
    ("fila", "help_categories_3", ""),
    ("pestana", "help_ai", "tab_ia"),
    ("fila", "help_ai_1", ""),
    ("fila", "help_ai_2", ""),
    ("fila", "help_ai_3", ""),
    ("fila", "help_ai_4", "guardar"),
    ("fila", "help_ai_5", ""),
    ("pestana", "help_web", "tab_web"),
    ("fila", "help_web_1", ""),
    ("fila", "help_web_2", ""),
    ("fila", "help_web_3", ""),
    ("fila", "help_web_4", ""),
    ("fila", "help_web_5", ""),
    ("fila", "help_web_6", ""),
    ("fila", "help_web_7", ""),
]


def registrar():
    instalar_estilo()
    Krita.instance().addDockWidgetFactory(
        DockWidgetFactory("galeriaReferencias", DockWidgetFactoryBase.DockRight, PanelGaleria))
