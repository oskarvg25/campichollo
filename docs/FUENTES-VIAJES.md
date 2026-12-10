# Directorio estatal de viajes de Campichollo

[Ver el catálogo público JSON](../data/fuentes-viajes.json) · [Ver las ejecuciones en GitHub Actions](../../../actions/workflows/fuentes-viajes.yml)

El directorio reúne webs de viajes, hoteles, campings, alojamientos rurales, apartamentos,
transportes, ocio y otros servicios. **Una fuente no es una oferta.** Las fichas del
directorio no garantizan una tarifa, una plaza ni la disponibilidad de un bungalow.
Los portales oficiales de las 17 comunidades autónomas, Ceuta y Melilla figuran en la base.

| Acceso | Qué hace Campichollo |
| --- | --- |
| `rss` | El radar lee el canal publicado y busca señales de descuento; estas no equivalen a una cotización. |
| `datos_abiertos` | Importa los registros públicos integrados de campings: Cataluña, Comunitat Valenciana, Navarra y Euskadi. |
| `api_metadatos` | El generador consulta la [API oficial de Datos.gob.es](https://datos.gob.es/es/accessible-apidata) para componer el directorio. |
| `metadatos_api` | Ficha localizada en el catálogo oficial. El bot consulta su título, zona, enlace y licencia en la API; no descarga ni integra automáticamente su contenido. |
| `manual` | Enlace para abrir y consultar. No se ha habilitado acceso automático. |
| `requiere_permiso` | No se automatiza: [Booking.com exige autorización expresa](https://www.booking.com/content/terms.html). |
| `api_no_conectada` | Hay documentación de API, pero no se ha conectado ni contratado; ejemplo: Amadeus. |

El flujo de GitHub está programado a las **03:31 UTC cada día**, independientemente
del teléfono. Consulta hasta 25 páginas de 50 registros por ejecución. En cada
actualización revisa las primeras páginas y continúa explorando las siguientes por
bloques, para ampliar el directorio sin recorrer todo el catálogo cada día. En caso
de error conserva el último catálogo publicado. Respeta las categorías geográficas que publique
cada fuente, deduplica URLs y no visita enlaces externos que extrae de los metadatos.
Si cambia el contenido, GitHub guarda el JSON en el repositorio. No envía Telegram
ni altera el horario de los informes de ofertas. Utiliza el ejecutor gratuito de Actions
para repositorios públicos y no necesita claves ni contratar servicios.

## Buscar según los parámetros del viaje

Desde un ordenador con Python 3.11 o posterior, en la carpeta del proyecto:

```bash
python3 agent/travel_sources.py buscar --categoria camping --zona Tarragona --personas 5
python3 agent/travel_sources.py buscar --categoria camping --zona Tarragona --entrada 2027-07-01 --salida 2027-07-05 --personas 5 --max-eur 650 --familia-numerosa
```

La primera consulta devuelve los enlaces pertinentes y las ofertas del catálogo que
acrediten capacidad suficiente. Cuando se indica presupuesto, la segunda exige
precio total en EUR para esas fechas y viajeros, no una tarifa «desde», un porcentaje
o un precio por noche. Si no hay datos suficientes, el resultado de ofertas puede estar
vacío aunque haya fuentes recomendadas. Los datos de la consulta no se publican.
No hay búsqueda de tarifas comerciales en directo ni un comando nuevo en Telegram.

## Ampliación

Edita `data/fuentes-viajes-base.tsv` para incorporar páginas manuales. Un mantenedor
puede ejecutar `python3 agent/travel_sources.py actualizar` o usar **Run workflow**
en la pestaña **Actions**. Para una fuente nueva que permita automatización, primero se
verifica su API, canal o licencia, límites y coste; después se añade el adaptador y se prueba.

## Desde Campichollo para Android

En **Ofertas → Dónde buscar** puedes filtrar el directorio por comunidad, provincia,
tipo de viaje, nombre y fuentes integradas. Vuelve a **Ofertas** para comparar la selección
con las fechas, número de viajeros y presupuesto guardados. La lista se actualiza al abrir
la app cuando hay conexión; sin cobertura puedes consultar la copia incluida o la última
descarga. Al pulsar una fuente, se abre su web en el navegador.
