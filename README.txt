REFERENCE GALLERY for Krita
===========================

Unofficial plugin. Adds a Krita panel with thumbnails of the images in a folder (for example,
pose references). Anything you add, delete or rename in the folder shows up automatically.
  - Click an image: copies its name to paste into the prompt (Ctrl+click: several).
  - Drag a thumbnail onto the canvas to add it. Right click: more options.
  - Each subfolder is a category. Search by name.
  - Green button: saves the canvas selection (or the whole canvas) to the gallery.
  - "?" button: help in tabs, plus the status of everything.
  - English and Spanish; follows Krita's language. More languages can be added.

With Krita AI Diffusion (optional)
----------------------------------
  If you have the Krita AI Diffusion plugin (Acly), the gallery adds the style
  "Reference Mannequin (Gallery)" when Krita starts: faceless mannequins on a white background.
  It is set up for DreamShaper 8 (SD 1.5) because it is fast, but any model works. The
  installer does NOT download any model.

How to install
--------------
  1. Close Krita completely.
  2. Unzip this file anywhere.
  3. (Optional) Double-click COMPROBAR.bat ("check"): shows what is there, changes nothing.
  4. Double-click INSTALAR.bat ("install"). It copies the plugin to
     %APPDATA%\krita\pykrita\galeria_referencias and enables it. A previous version is
     backed up first, and any languages you added are kept.
  5. Open Krita. If the panel does not show: Settings > Dockers > Reference Gallery.
  6. In the panel click the galleries button (top right) -> "New gallery…" or "Add existing folder…".
  7. (Optional) To try it with ready-made images, add the galeria_ejemplo folder.
     Move it somewhere permanent first, for example to Pictures.

  The installer needs Python 3.8+ (it uses the AI Diffusion server's Python if present).
  Without Python: close Krita, copy the contents of the "plugin" folder into
  %APPDATA%\krita\pykrita, open Krita, enable "Reference Gallery" in
  Settings > Configure Krita > Python Plugin Manager, and restart Krita.

How to uninstall
----------------
  Close Krita and double-click DESINSTALAR.bat ("uninstall"). Your images, the gallery
  settings and the AI Diffusion style are not deleted.

Adding a language
-----------------
  In %APPDATA%\krita\pykrita\galeria_referencias\idiomas copy en.json, rename it with your
  language code (fr.json, de.json…) and change only the texts on the right.
