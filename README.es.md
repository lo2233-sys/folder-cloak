<div align="center">
  <img src="docs/app-icon.png" alt="Folder Cloak Logo" width="112" height="112" />
  <h1>Folder Cloak</h1>
  <p><strong>Anonimiza carpetas y documentos en un clic — 100% sin conexión, nunca modifica tus archivos originales y es reversible.</strong></p>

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

Arrastra tu carpeta a **Folder Cloak**, indica qué palabras ocultar (por ejemplo, `Empresa XYZ → Cliente A`) y haz clic en iniciar. En segundos ocultará **nombres de carpetas, nombres de archivos, contenido de documentos y metadatos ocultos del autor**.

## ¿Por qué es seguro?

- **100% sin conexión (Offline)**: Todo se procesa localmente en tu Mac o PC con Windows. Nada se sube a internet.
- **Tus originales nunca se tocan**: Siempre crea una copia nueva (`<carpeta>_masked`) y trabaja únicamente sobre esa copia.
- **Vista previa antes de aplicar (Dry-Run)**: Revisa todas las coincidencias, fórmulas de Excel y páginas PDF escaneadas antes de ejecutar, y desmarca lo que no quieras modificar.
- **Restauración en un clic**: Cada proceso guarda un archivo `cloak_map.json` que te permite devolver los nombres y documentos editables a su estado original en cualquier momento.

## Archivos compatibles

- **Todas las carpetas y nombres de archivo**: Compatible con cualquier extensión, además de un modo anónimo (`File_001`, `Dir_001`).
- **Word (`.docx`)**: Reemplaza texto en párrafos, tablas, encabezados, pies de página y cuadros de texto **sin perder el formato**.
- **Excel (`.xlsx` / `.xlsm`)**: Reemplaza celdas de texto y nombres de hojas, **protege las fórmulas `=`** y conserva macros en `.xlsm`.
- **PowerPoint (`.pptx`)**: Textos, tablas, formas agrupadas y **notas del orador**.
- **PDF (`.pdf`)**: **Redacción física real** (elimina permanentemente el texto subyacente para que no se pueda copiar ni buscar) y avisa si detecta páginas escaneadas.
- **Texto plano**: `.txt`, `.md`, `.csv`, `.json`, `.yaml`, `.xml`, `.html`, `.log`, etc.
- **Office antiguo y WPS (`.doc` / `.xls` / `.ppt` / `.wps` / `.et` / `.dps`)**: Convierte automáticamente las copias al formato moderno antes de anonimizar (usando LibreOffice, `textutil` de macOS o Office / WPS COM en Windows).

## Empieza en 3 pasos

1. **Descarga**: Ve a **[Releases](../../releases)** y baja el instalador (`.dmg` para macOS, `.exe` / `.msi` para Windows).
2. **Arrastra la carpeta y define reglas**: Añade las palabras a reemplazar (o importa una lista CSV/JSON).
3. **Previsualiza y aplica**: Haz clic en **Vista previa (Dry-Run)** y luego en **Copiar y anonimizar**. Para restaurar, usa la pestaña **Restaurar** con `cloak_map.json`.

## Licencia

[MIT License](./LICENSE)
