# 🖼️ Reference Gallery for Krita · Galería de referencias para Krita

*[Español más abajo](#español)*

![Krita](https://img.shields.io/badge/Krita-5.2%2B-3860A8?logo=krita&logoColor=white)
![Platform](https://img.shields.io/badge/platform-Windows-0078D6?logo=windows&logoColor=white)
![License](https://img.shields.io/badge/license-MIT-blue)

[![Watch the demo](https://img.youtube.com/vi/R6xvTdu7IP8/maxresdefault.jpg)](https://www.youtube.com/watch?v=R6xvTdu7IP8)
<br><sub>▶️ Click to watch the demo video on YouTube</sub>

A Krita docker that shows the images in a folder as thumbnails (for example, pose references).
Anything you add, delete or rename in the folder shows up on its own.

- 🖱️ **Click** an image to copy its name, ready to paste into an AI prompt (**Ctrl+click** for several).
- 🎯 **Drag** a thumbnail onto the canvas to add it. **Right click** for more: copy image, insert as layer,
  open as document, show in Explorer.
- 🗂️ **Several galleries**, each with its own folder (for example, one per character). Switch with the top
  drop-down; the button next to it creates a gallery, adds a folder, changes its folder, renames it or removes it
  from the list (never deletes images). Each gallery remembers its category and thumbnail size.
- 📁 Each **subfolder is a category**. Search by name. Adjustable thumbnail size.
- 💾 **Green button**: saves the canvas selection (or the whole canvas) to the gallery, with the name and
  category you choose. The new image is briefly highlighted.
- ❓ **"?" button**: help in tabs, plus a status check (folder, Krita AI Diffusion, style, model).
- 🌐 **English and Spanish**, following Krita's language. More languages can be added without touching
  the code (see below).

### 🤖 With Krita AI Diffusion (optional)

If you use [Krita AI Diffusion](https://github.com/Acly/krita-ai-diffusion), the gallery adds a
**"Reference Mannequin (Gallery)"** style to it when Krita starts: faceless mannequins on a white
background, to create your own pose references. It is set up for DreamShaper 8 (SD 1.5) because it is
fast, but any model works. Nothing is downloaded, and if you edit the style the gallery never
overwrites it.

### 📦 Install (Windows)

1. Download `galeria_referencias_krita.zip` from [Releases](../../releases) and unzip it anywhere.
2. Close Krita completely.
3. Double-click **`INSTALAR.bat`** (install). `COMPROBAR.bat` (check) shows the status without
   changing anything; `DESINSTALAR.bat` (uninstall) removes the plugin.
4. Open Krita. If the panel does not show: *Settings → Dockers → Reference Gallery*.
5. Click the galleries button (top right of the panel) → **New gallery…** or **Add existing folder…**.
   If you used an earlier version, your folder is already there as the first gallery.
6. Optional: to try it with ready-made images, use **Add existing folder…** and choose `galeria_ejemplo`
   (keep that folder somewhere permanent, for example in Pictures).

**Example gallery:** 63 images in `galeria_ejemplo`: clothes, actions and a wooden mannequin in several
poses. Clothes and actions were made with AI, and the file name is usually the prompt.

The installer needs Python 3.8+ (it uses the AI Diffusion server's Python if there is one). Without
Python, install by hand: copy the contents of the `plugin` folder into `%APPDATA%\krita\pykrita`,
then enable *Reference Gallery* in *Settings → Configure Krita → Python Plugin Manager* and restart.

Updating keeps a backup of the previous version and any languages you added. Uninstalling never
deletes your images, the gallery settings or the AI Diffusion style.

Requires Krita 5.2 or later.

### 🌐 Add a language

Copy `idiomas/en.json`, rename it with your language code (`fr.json`, `de.json`, `pt.json`…) and
change only the text on the right of each line. The left side (`btn_folder`, `tip_save`…) is an
identifier, and anything in braces like `{name}` is filled in by the program. Missing lines fall back
to English. The language can be switched instantly from the "?" window.

---

## 🖼️ Español

Un panel para Krita que muestra en miniatura las imágenes de una carpeta (por ejemplo, poses de
referencia). Lo que añadas, borres o renombres en la carpeta aparece solo.

- 🖱️ **Clic** en una imagen: copia su nombre para pegarlo en el prompt de la IA (**Ctrl+clic**: varias).
- 🎯 **Arrastrar** una miniatura al lienzo la añade. **Clic derecho**: copiar imagen, insertar como capa,
  abrir como documento, mostrar en el Explorador.
- 🗂️ **Varias galerías**, cada una con su carpeta (por ejemplo, una por personaje). Se cambia con el desplegable
  de arriba; el botón de al lado crea una galería, añade una carpeta, cambia su carpeta, la renombra o la quita de
  la lista (nunca borra imágenes). Cada galería recuerda su categoría y su tamaño de miniaturas.
- 📁 Cada **subcarpeta es una categoría**. Buscador por nombre. Tamaño de miniaturas ajustable.
- 💾 **Botón verde**: guarda en la galería la selección del lienzo (o el lienzo entero), con el nombre y
  la categoría que elijas. La imagen nueva se marca en verde un momento.
- ❓ **Botón "?"**: ayuda con pestañas y comprobación del estado (carpeta, Krita AI Diffusion, estilo, modelo).
- 🌐 **Español e inglés**, según el idioma de Krita. Se pueden añadir idiomas sin tocar el código.

### 🤖 Con Krita AI Diffusion (opcional)

Si usas [Krita AI Diffusion](https://github.com/Acly/krita-ai-diffusion), al abrir Krita la galería
le añade el estilo **"Maniquí de referencia (Galería)"**: maniquíes sin cara sobre fondo blanco, para
crear tus propias poses. Viene preparado para DreamShaper 8 (SD 1.5) por ser rápido, pero sirve
cualquier modelo. No se descarga nada y, si cambias el estilo, la galería no lo sobrescribe.

### 📦 Instalar (Windows)

1. Descarga `galeria_referencias_krita.zip` desde [Releases](../../releases) y descomprímelo.
2. Cierra Krita del todo.
3. Doble clic en **`INSTALAR.bat`**. `COMPROBAR.bat` dice cómo está todo sin cambiar nada;
   `DESINSTALAR.bat` quita el plugin.
4. Abre Krita. Si el panel no aparece: *Preferencias → Paneles → Galería de referencias*.
5. Pulsa el botón de galerías (arriba a la derecha del panel) → **Nueva galería…** o **Añadir carpeta existente…**.
   Si usabas una versión anterior, tu carpeta ya aparece como primera galería.
6. Opcional: para probarla con imágenes ya hechas, usa **Añadir carpeta existente…** y elige `galeria_ejemplo`
   (deja antes esa carpeta en un sitio fijo, por ejemplo en Imágenes).

**Galería de ejemplo:** 63 imágenes en `galeria_ejemplo`: ropa, acciones y un maniquí de madera en varias
poses. La ropa y las acciones están hechas con IA, y el nombre del archivo suele ser el prompt.

El instalador necesita Python 3.8 o superior (usa el del servidor de AI Diffusion si lo hay). Sin
Python, a mano: copia el contenido de la carpeta `plugin` en `%APPDATA%\krita\pykrita`, activa
*Galería de referencias* en *Preferencias → Configurar Krita → Gestor de complementos de Python* y
reinicia Krita.

Al actualizar se guarda una copia de la versión anterior y se conservan los idiomas que hayas añadido.
Al desinstalar no se borran tus imágenes, los ajustes ni el estilo de AI Diffusion.

Necesita Krita 5.2 o superior.

### 🌐 Añadir un idioma

Copia `idiomas/en.json`, renómbralo con el código de tu idioma (`fr.json`, `de.json`, `pt.json`…) y
cambia solo el texto de la derecha de cada línea. La parte de la izquierda (`btn_folder`,
`tip_save`…) es un identificador, y lo que va entre llaves como `{name}` lo rellena el programa. Lo
que falte sale en inglés. El idioma se cambia al momento desde la ventana "?".

---

MIT License · Unofficial plugin, not affiliated with Krita or KDE.
