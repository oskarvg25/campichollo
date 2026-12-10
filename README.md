# Campichollo 🏕️
Campings y escapadas. Aplicación Android nativa en React Native y Expo. No es una web y no requiere cuenta en la aplicación.

## Qué hace
- Campings, hoteles, vuelos y otras escapadas, con filtros por tipo, zona y familia numerosa. En campings se requieren al menos **5 plazas en el mismo alojamiento**.
- Favoritos, zonas preferidas y el último catálogo descargado se guardan en el móvil. La conexión se necesita para actualizar y abrir las webs de las ofertas.
- Comercios asociados identificados por su fuente, no solo por cercanía. No se presupone que una ventaja de una asociación se aplique a todos los viajeros.
- Informes e histórico de cambios. El agente guarda los registros en `data/history.sqlite3`, publica un resumen de datos para la app y actualiza `data/offers.json`.
- Alertas locales por oferta nueva o bajada comparable de al menos el 10 %, con prioridad para las zonas favoritas. La primera descarga no manda alertas. Android decide cuándo permite sincronizar en segundo plano: no hay entrega instantánea garantizada y el cierre forzoso puede impedir alertas hasta abrir la app.

## Activar tu catálogo en GitHub sin programar
1. Descarga y descomprime el ZIP del proyecto en un ordenador. No incluyas archivos personales ni credenciales en el repositorio. El catálogo es público; las preferencias y los favoritos no se suben.
2. En [GitHub Desktop](https://desktop.github.com/) inicia sesión. Elige **File → New repository**; pon `campichollo`, elige una carpeta y pulsa **Create repository**.
3. Pulsa **Show in Explorer / Finder**. Copia el **contenido** del ZIP a esa carpeta, no la carpeta contenedora. Asegúrate de copiar también la carpeta oculta `.github`: en Mac puedes mostrar archivos ocultos con **Cmd + Mayús + .**; en Windows marca **Ver → Mostrar → Elementos ocultos**.
4. En GitHub Desktop selecciona los archivos, escribe «Versión inicial» y pulsa **Commit to main**. Pulsa **Publish repository**, desmarca **Keep this code private** y confirma. Si el repositorio ya existe, actualízalo en vez de volver a crearlo.
5. En github.com abre el repositorio y ve a **Actions → Actualizar ofertas de camping → Run workflow → Run workflow**. Cuando termine en verde, comprueba que `data/offers.json` ha cambiado. A partir de ahí el flujo está programado una vez al día; no depende del móvil. Si la organización bloquea el permiso de escritura, revisa **Settings → Actions → General → Workflow permissions**.
6. Si instalas una APK que todavía no incluía la URL de tu repo, en **Ajustes** de la app pega la URL *Raw* de `data/offers.json` (abre el archivo en GitHub y pulsa **Raw**). No pegues la URL de la página de GitHub con `/blob/`. En el primer arranque, la app también puede mostrar una copia de partida.
7. Si aún no tienes APK o quieres recompilar: **Actions → Compilar APK Android → Run workflow → Run workflow**. Al terminar en verde, abre la ejecución y baja **Campichollo-Android** en **Artifacts**. Descomprime y abre `Campichollo.apk` en tu Android. Si el teléfono pregunta, permite instalaciones desde la app que estés usando para abrir el APK y vuelve a desactivar ese permiso después.

Los runners estándar de un repositorio público son gratuitos. No añadas un método de pago ni actives servicios de pago. GitHub puede retrasar un horario y desactivar un programador público con 60 días sin actividad; el agente registra y publica sus revisiones, y puedes verificar **Actions** si deja de actualizarse.

## Cobertura y límites
Consulta [las fuentes, condiciones y límites](docs/SOURCES.md). Un beneficio general o de socios no es un precio de reserva ni confirma disponibilidad. No se recopilan tarifas ni se rastrean webs que no autoricen la consulta automática. Ciertas categorías solo tienen beneficios verificados y no precios en directo. Lee el proveedor antes de reservar.

## Comprobar y compilar en un entorno de desarrollo
1. `npm ci && npm test` comprueba la lógica local.
2. `python3 -m unittest discover -s agent -p 'test_*.py'` prueba el agente.
3. `python3 agent/update.py` ejecuta la actualización manual.
4. `scripts/compilar-android.sh` prepara el proyecto Expo y compila la APK (Node, JDK y Android SDK instalados).
5. La APK de prueba de GitHub usa la firma de desarrollo que configura Expo. Android exige la misma firma para actualizar sin desinstalar. Antes de distribuir versiones definitivas, configura una clave privada estable y guárdala fuera del repositorio. No publiques claves ni tokens.

## Informe diario privado

Consulta [cómo enlazar Telegram](docs/TELEGRAM.md).

## Directorio estatal de fuentes de viajes

[Guía del directorio automático](docs/FUENTES-VIAJES.md) · [Catálogo público JSON](data/fuentes-viajes.json).
