<div align="center">
  <img src="docs/app-icon.png" alt="Folder Cloak Logo" width="112" height="112" />
  <h1>Folder Cloak</h1>
  <p><strong>Detecta datos sensibles en tu equipo, revisa los resultados y crea una copia anonimizada.</strong></p>

  <p>
    <a href="./README.md">简体中文</a> ·
    <a href="./README.en.md">English</a> ·
    <a href="./README.ja.md">日本語</a> ·
    <a href="./README.ko.md">한국어</a> ·
    <strong>Español</strong> ·
    <a href="./README.fr.md">Français</a>
  </p>
</div>

---

## ¿Para qué sirve?

¿Necesitas compartir contratos, hojas de cálculo o carpetas completas con una **IA**, un **cliente** o un **colaborador externo** sin exponer nombres de empresas, personas o códigos confidenciales?

Arrastra un archivo o carpeta a **Folder Cloak**. Revisa los resultados y edita los reemplazos antes de crear la copia. Si eliges un único PDF, los demás archivos de la carpeta quedan fuera del proceso.

La página original del PDF aparece a la derecha. Recorre las coincidencias en documentos, celdas y nombres de archivos o carpetas. Revisa aparte los objetos incrustados y los archivos comprimidos.

## ¿Por qué es seguro?

- **100% sin conexión (Offline)**: Todo se procesa localmente en tu Mac o PC con Windows. Nada se sube a internet.
- **Tus originales nunca se tocan**: Siempre crea una copia nueva (`<carpeta>_masked`) y trabaja únicamente sobre esa copia.
- Las sugerencias dudosas aparecen desmarcadas. Los archivos desmarcados se copian sin cambios. No compartas el archivo independiente `*_cloak_map.json`. No permite recuperar el contenido borrado en PDF o imágenes.
- **Restauración en un clic**: Cada proceso guarda un archivo `*_cloak_map.json` que te permite devolver los nombres y documentos editables a su estado original en cualquier momento.

## Archivos compatibles

- **Todas las carpetas y nombres de archivo**: Compatible con cualquier extensión, además de un modo anónimo (`File_001`, `Dir_001`).
- **Word (`.docx`)**: Reemplaza texto en párrafos, tablas, encabezados, pies de página y cuadros de texto **sin perder el formato**.
- **Excel (`.xlsx` / `.xlsm`)**: Reemplaza celdas de texto y nombres de hojas, **protege las fórmulas `=`** y conserva macros en `.xlsm`.
- **PowerPoint (`.pptx`)**: Textos, tablas, formas agrupadas y **notas del orador**.
- **PDF** Lee texto, campos editables e imágenes escaneadas en el equipo, incluso en páginas mixtas. Elimina el texto seleccionado y los píxeles correspondientes. Revisa las páginas señaladas y los adjuntos antes de compartir.
- **Texto plano**: `.txt`, `.md`, `.csv`, `.json`, `.yaml`, `.xml`, `.html`, `.log`, etc.
- **Office antiguo y WPS (`.doc` / `.xls` / `.ppt` / `.wps` / `.et` / `.dps`)**: Convierte automáticamente las copias al formato moderno antes de anonimizar (usando LibreOffice, `textutil` de macOS o Office / WPS COM en Windows).

## Empieza en 3 pasos

1. **Descarga**: Ve a **[Releases](../../releases)** y baja el instalador (`.dmg` para macOS, `.exe` / `.msi` para Windows).
2. Selecciona un archivo o carpeta y las categorías que quieras detectar. También puedes añadir reglas manuales.
3. Pulsa **Escanear y revisar**, comprueba la ubicación y los reemplazos y elige **Crear copia anonimizada**.

## Licencia

[MIT License](./LICENSE)
